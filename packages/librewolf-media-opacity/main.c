#include <gio/gio.h>
#include <gio/gunixsocketaddress.h>
#include <playerctl/playerctl.h>
#include <string.h>

G_DEFINE_AUTOPTR_CLEANUP_FUNC(PlayerctlPlayer, g_object_unref)
G_DEFINE_AUTOPTR_CLEANUP_FUNC(PlayerctlPlayerManager, g_object_unref)

typedef struct {
    GMainLoop *loop;
    PlayerctlPlayerManager *manager;
    GDBusConnection *bus;
    GSocketClient *client;
    char *control_path;
    guint pending;
    int applied;
    gboolean failed;
} App;

static GSocketConnection *connect_socket(App *app, const char *path, GError **error) {
    g_autoptr(GSocketAddress) address = g_unix_socket_address_new(path);
    return g_socket_client_connect(app->client, G_SOCKET_CONNECTABLE(address), NULL, error);
}

static gboolean apply_rule(App *app, gboolean playing) {
    g_autoptr(GError) error = NULL;
    g_autoptr(GSocketConnection) connection = connect_socket(app, app->control_path, &error);
    const char *request = playing
        ? "eval if librewolfMediaRule then librewolfMediaRule:set_enabled(true) end"
        : "eval if librewolfMediaRule then librewolfMediaRule:set_enabled(false) end";
    char reply[256] = {0};
    if (connection && g_output_stream_write_all(g_io_stream_get_output_stream(G_IO_STREAM(connection)),
                                               request, strlen(request), NULL, NULL, &error)) {
        gsize length = 0;
        if (g_input_stream_read_all(g_io_stream_get_input_stream(G_IO_STREAM(connection)),
                                    reply, 2, &length, NULL, &error) &&
            length == 2 && strcmp(reply, "ok") == 0)
            return TRUE;
    }
    g_warning("Cannot update LibreWolf opacity: %s", error ? error->message : reply);
    return FALSE;
}

static gboolean refresh(gpointer data) {
    App *app = data;
    app->pending = 0;
    gboolean playing = FALSE;
    GList *players = NULL;
    g_object_get(app->manager, "players", &players, NULL);
    for (GList *item = players; item; item = item->next) {
        PlayerctlPlaybackStatus status;
        g_object_get(item->data, "playback-status", &status, NULL);
        playing |= status == PLAYERCTL_PLAYBACK_STATUS_PLAYING;
    }
    if (app->applied != (int)playing) {
        if (!apply_rule(app, playing)) {
            app->failed = TRUE;
            g_main_loop_quit(app->loop);
        } else {
            app->applied = playing;
            g_message("LibreWolf media opacity: %s", playing ? "opaque" : "normal");
        }
    }
    return G_SOURCE_REMOVE;
}

static void schedule_refresh(App *app) {
    // Defer until playerctl finishes updating its status/list, coalescing events.
    if (!app->pending)
        app->pending = g_idle_add(refresh, app);
}

static void status_changed(PlayerctlPlayer *player, PlayerctlPlaybackStatus status, App *app) {
    (void)player;
    (void)status;
    schedule_refresh(app);
}

static void player_vanished(PlayerctlPlayerManager *manager, PlayerctlPlayer *player, App *app) {
    (void)manager;
    (void)player;
    schedule_refresh(app);
}

static void name_appeared(PlayerctlPlayerManager *manager, PlayerctlPlayerName *name, App *app) {
    // LibreWolf advertises a Firefox MPRIS name. Check DesktopEntry as well so
    // another Firefox-based browser cannot activate the LibreWolf rule.
    if (name->source != PLAYERCTL_SOURCE_DBUS_SESSION ||
        !(g_str_equal(name->name, "firefox") || g_str_equal(name->name, "librewolf")))
        return;
    g_autofree char *bus_name = g_strconcat("org.mpris.MediaPlayer2.", name->instance, NULL);
    g_autoptr(GVariant) reply = g_dbus_connection_call_sync(
        app->bus, bus_name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
        g_variant_new("(ss)", "org.mpris.MediaPlayer2", "DesktopEntry"), G_VARIANT_TYPE("(v)"),
        G_DBUS_CALL_FLAGS_NO_AUTO_START, 2000, NULL, NULL);
    if (!reply)
        return;
    g_autoptr(GVariant) desktop = NULL;
    g_variant_get(reply, "(v)", &desktop);
    if (!g_variant_is_of_type(desktop, G_VARIANT_TYPE_STRING) ||
        !g_str_equal(g_variant_get_string(desktop, NULL), "librewolf"))
        return;

    g_autoptr(GError) error = NULL;
    g_autoptr(PlayerctlPlayer) player = playerctl_player_new_from_name(name, &error);
    if (!player) {
        g_warning("Cannot watch LibreWolf player: %s", error->message);
        return;
    }
    g_signal_connect(player, "playback-status", G_CALLBACK(status_changed), app);
    playerctl_player_manager_manage_player(manager, player);
    schedule_refresh(app);
}

static gboolean compositor_event(GIOChannel *channel, GIOCondition condition, gpointer data) {
    App *app = data;
    if (condition & (G_IO_HUP | G_IO_ERR | G_IO_NVAL)) {
        app->failed = TRUE;
        g_main_loop_quit(app->loop);
        return G_SOURCE_REMOVE;
    }
    while (TRUE) {
        g_autofree char *line = NULL;
        GIOStatus status = g_io_channel_read_line(channel, &line, NULL, NULL, NULL);
        if (status == G_IO_STATUS_AGAIN)
            break;
        if (status != G_IO_STATUS_NORMAL) {
            app->failed = TRUE;
            g_main_loop_quit(app->loop);
            return G_SOURCE_REMOVE;
        }
        if (g_str_has_prefix(line, "configreloaded>>")) {
            app->applied = -1;
            schedule_refresh(app);
        }
    }
    return G_SOURCE_CONTINUE;
}

int main(int argc, char **argv) {
    gboolean reset = argc == 2 && strcmp(argv[1], "--reset") == 0;
    if (argc != 1 && !reset) {
        g_printerr("Usage: %s [--reset]\n", argv[0]);
        return 1;
    }
    const char *runtime = g_getenv("XDG_RUNTIME_DIR");
    const char *signature = g_getenv("HYPRLAND_INSTANCE_SIGNATURE");
    if (!runtime || !signature) {
        g_printerr("A Hyprland session is required\n");
        return 1;
    }
    g_autofree char *directory = g_build_filename(runtime, "hypr", signature, NULL);
    g_autofree char *control_path = g_build_filename(directory, ".socket.sock", NULL);
    g_autoptr(GSocketClient) client = g_socket_client_new();
    g_socket_client_set_timeout(client, 2);
    App app = {.client = client, .control_path = control_path, .applied = -1};
    if (reset)
        return apply_rule(&app, FALSE) ? 0 : 1;

    g_autoptr(GError) error = NULL;
    g_autoptr(GMainLoop) loop = g_main_loop_new(NULL, FALSE);
    app.loop = loop;
    // Subscribe before reading initial player state to avoid losing a transition.
    g_autofree char *events_path = g_build_filename(directory, ".socket2.sock", NULL);
    g_autoptr(GSocketConnection) events = connect_socket(&app, events_path, &error);
    if (!events) {
        g_printerr("Cannot watch Hyprland: %s\n", error->message);
        return 1;
    }
    GIOChannel *channel = g_io_channel_unix_new(g_socket_get_fd(g_socket_connection_get_socket(events)));
    g_io_channel_set_encoding(channel, NULL, NULL);
    g_io_channel_set_flags(channel, G_IO_FLAG_NONBLOCK, NULL);
    guint watch = g_io_add_watch(channel, G_IO_IN | G_IO_HUP | G_IO_ERR | G_IO_NVAL,
                                compositor_event, &app);
    g_autoptr(GDBusConnection) bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &error);
    if (!bus) {
        g_printerr("Cannot connect to session bus: %s\n", error->message);
        return 1;
    }
    app.bus = bus;
    g_autoptr(PlayerctlPlayerManager) manager = playerctl_player_manager_new(&error);
    if (!manager) {
        g_printerr("Cannot watch media players: %s\n", error->message);
        return 1;
    }
    app.manager = manager;
    g_signal_connect(manager, "name-appeared", G_CALLBACK(name_appeared), &app);
    g_signal_connect(manager, "player-vanished", G_CALLBACK(player_vanished), &app);
    GList *names = NULL;
    g_object_get(manager, "player-names", &names, NULL);
    for (GList *item = names; item; item = item->next)
        name_appeared(manager, item->data, &app);
    schedule_refresh(&app);
    g_main_loop_run(loop);
    if (app.pending)
        g_source_remove(app.pending);
    if (g_main_context_find_source_by_id(NULL, watch))
        g_source_remove(watch);
    g_io_channel_unref(channel);
    return app.failed ? 1 : 0;
}
