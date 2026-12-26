#pragma once

#include "mechanics.hpp"

// A separate kernel for calibrated SourceTV landings. All coordinates here
// are CS units relative to the native smoke entity, not to the floor node.
namespace dust {
inline double smoke_density(const unsigned char *grid, double x, double y, double z) {
    x = x * .05 + 15.5;
    y = y * .05 + 15.5;
    z = z * .05 + 15.5;
    if (!(x>=0 && x<31 && y>=0 && y<31 && z>=0 && z<31)) return 0.;
    int i = int(x), j = int(y), k = int(z);
    x -= i; y -= j; z -= k;
    const auto *p = grid + i + j*32 + k*1024;
    auto row = [&](int n) { return p[n]*(1.-x) + p[n+1]*x; };
    auto plane = [&](int n) { return row(n)*(1.-y) + row(n+32)*y; };
    return .25 * (plane(0)*(1.-z) + plane(1024)*z);
}

inline double smoke_depth(const unsigned char *grid, double x, double y, double z,
                          double dx, double dy, double dz) {
    // Clip before stepping. In particular, a wall of smoke beyond a target
    // cannot obscure it. The 32^3 grid is trilinear, not a union of boxes.
    Interval t;
    if (!t.clip(x,dx,-310.,310.,1e-10) || !t.clip(y,dy,-310.,310.,1e-10)
        || !t.clip(z,dz,-310.,310.,1e-10)) return 0.;
    double span = t.end - t.start;
    double length = span * std::sqrt(dx*dx + dy*dy + dz*dz);
    int steps = std::max(1,int(std::ceil(length / 8.)));
    double stride = span/steps, total = 0.;
    for (int i=0; i<steps; ++i) {
        double u = t.start + (i+.5)*stride;
        total += smoke_density(grid, x+dx*u, y+dy*u, z+dz*u);
    }
    return total * length / steps;
}
} // namespace dust
