{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,
  desktop-file-utils,
  libGL,
  vulkan-loader,
  wayland,
  libxkbcommon,
  libx11,
  libxcursor,
  libxrandr,
  libxi,
  libxcb,
  fontconfig,
}:

stdenv.mkDerivation rec {
  pname = "artcraft-launcher";
  version = "0.20.7";

  src = fetchurl {
    url = "https://github.com/storytold/craft-launcher/releases/download/v${version}/${pname}-${version}-linux-x86_64.tar.gz";
    hash = "sha256-/ZOhreK5Ofqyp1ObXsgXT8Rsj3BJDApZPE03vb08qaY=";
  };

  nativeBuildInputs = [
    autoPatchelfHook
    desktop-file-utils
  ];
  buildInputs = [ stdenv.cc.cc.lib ];
  # egui loads its windowing and graphics libraries at runtime.
  runtimeDependencies = map lib.getLib [
    libGL
    vulkan-loader
    wayland
    libxkbcommon
    libx11
    libxcursor
    libxrandr
    libxi
    libxcb
    fontconfig
  ];

  dontBuild = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out"
    cp -r bin share "$out/"
    desktop-file-edit --set-generic-name='Craft creative apps' \
      "$out/share/applications/ai.storyteller.artcraft-launcher.desktop"
    desktop-file-validate "$out/share/applications/ai.storyteller.artcraft-launcher.desktop"
    runHook postInstall
  '';

  meta = {
    description = "Install, update and open the Craft App Suite";
    homepage = "https://github.com/storytold/craft-launcher";
    license = with lib.licenses; [
      asl20
      mit
    ];
    platforms = [ "x86_64-linux" ];
    mainProgram = "artcraft-launcher";
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
  };
}
