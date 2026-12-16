// SPDX-License-Identifier: MIT
#include "geometry.hpp"
#include <cassert>
using namespace FullEdges;
int main() {
    Box laptop{-1920, 120, 1920, 1200}, bottom{0, 0, 2560, 1440}, top{320, -1080, 1920, 1080};
    constexpr auto acer = "Acer Technologies KG251Q T8ZAA0048563";
    const Output upper{top, acer}, lower{bottom, "P2510S"};
    auto result = route(std::vector{upper, lower}, {1280, -10}, {4, -8});
    assert(!result.destination && result.delta.x == 3 && result.delta.y == -6);
    result = route(std::vector{upper, lower}, {1280, -1}, {0, 4});
    assert(result.destination && result.destination->x == 1280 && result.destination->y == 2);
    for (auto inactive : {Output{top, acer, false}, Output{top, acer, true, false},
                          Output{top, acer, true, true, true}}) {
        auto outputs = std::vector{inactive, lower};
        auto from = route(outputs, {1280, -1}, {0, 4});
        assert(!from.destination && from.delta.y == 4);
        assert(!route(outputs, {1280, 1}, {0, -4}).destination);
    }
    assert(!route(std::vector{upper, lower}, {0, -20}, {0, 40}).destination);
    auto invalid = route(std::vector{upper, lower}, {1280, -1}, {NAN, 4});
    assert(!invalid.destination && std::isnan(invalid.delta.x) && invalid.delta.y == 4);
    auto motion = pointerDelta(acer, top, {-0.5, 4});
    assert(motion.x == -0.375 && motion.y == 3);
    assert(pointerDelta("another 1080p display", top, {4, 0}).x == 4);
    assert(pointerDelta("BOE NV140WUM-N4H", laptop, {4, 0}).x == 4);
    assert(pointerDelta("P2510S", bottom, {4, 0}).x == 4);
    assert(pointerDelta(acer, {0, -1440, 2560, 1440}, {4, 0}).x == 4);
    // The reduced movement must also determine when the pointer crosses.
    assert(!cross(top, {bottom}, {1280, -3.5}, motion));
    assert(cross(top, {bottom}, {1280, -2.5}, motion));
    // The extreme upper corners of the lower screen have no geometric overlap.
    auto p = cross(bottom, {top, laptop}, {2500, 1}, {0, -5});
    assert(p && p->x > 2190 && p->x < 2240 && p->y == -2);
    p = cross(bottom, {top, laptop}, {20, 1}, {0, -5});
    assert(p && p->x >= 320 && p->x < 340);
    p = cross(top, {bottom, laptop}, {1280, -1}, {0, 5});
    assert(p && p->x == 1280 && p->y == 2);
    p = cross(laptop, {bottom, top}, {-1, 720}, {5, 0});
    assert(p && p->x == 2 && p->y == 720);
    p = cross(bottom, {laptop, top}, {1, 1420}, {-5, 0});
    assert(p && p->x == -2 && p->y > 1300 && p->y < 1320);
    assert(!cross(bottom, {top, laptop}, {2559, 800}, {5, 0}));
    assert(!cross(bottom, {top, laptop}, {1000, 800}, {1, 0}));
    assert(!cross(bottom, {}, {1, 10}, {-5, 0}));
    // Diagonal-only and physically separated displays are not neighbours.
    assert(!cross(bottom, {{2560, -1080, 1920, 1080}}, {2559, 1}, {5, -5}));
    assert(!cross(bottom, {{3000, 0, 1920, 1080}}, {2559, 800}, {5, 0}));
}
