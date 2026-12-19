#pragma once

#include <algorithm>
#include <cmath>
#include <queue>
#include <tuple>

namespace dust {
using std::max;
using std::min;

struct Waypoint {
    double priority, cost;
    int node;
    bool operator<(const Waypoint &other) const {
        // priority_queue is a max-heap. Preserve Python's lexicographic
        // min-heap order when two ways around a teammate have the same cost.
        return std::tie(priority, cost, node) >
               std::tie(other.priority, other.cost, other.node);
    }
};

class Frontier {
    std::priority_queue<Waypoint> pending;
public:
    void push(double priority, double cost, int node) {
        pending.push({priority, cost, node});
    }
    bool empty() const { return pending.empty(); }
    Waypoint pop() {
        const auto best = pending.top();
        pending.pop();
        return best;
    }
};

// Common open-box slab test for bullet rays and swept standing hulls.
struct Interval {
    double start = 0., end = 1.;
    bool clip(double p, double d, double lo, double hi, double epsilon) {
        if (std::abs(d) < epsilon) return lo < p && p < hi;
        double a = (lo - p) / d, b = (hi - p) / d;
        start = max(start, min(a, b));
        end = min(end, max(a, b));
        return start < end;
    }
};

enum Endpoint { free_motion, target_point, lower_bound, upper_bound };
struct Step { double position, speed; Endpoint snap = free_motion; };

// Positions are either CS units (lateral) or distance along a nav edge.
// Braking and acceleration are sequential, in the same 25 ms interval.
inline double coast(double speed, double friction, double stop, double dt) {
    const double drag = friction * max(stop, std::abs(speed)) * dt;
    return std::copysign(max(0., std::abs(speed) - drag), speed);
}

inline Step along(double fraction, double length, double speed, int sign,
                  double limit, double cap, double dt, double friction,
                  double stop, double accel) {
    double next = coast(speed, friction, stop, dt);
    if (sign) next += sign * min(accel * limit * dt, max(0., cap - sign * next));
    return {fraction * length + (speed + next) * .5 * dt, next};
}

inline Step lateral(double position, double speed, bool held, double target,
                    double cap, double limit, double low, double high, double dt,
                    double friction, double stop, double accel) {
    double next = coast(speed, friction, stop, dt);
    if (held) {
        const double change = accel * limit * dt;
        const double remaining = target - position;
        const double braking = std::sqrt(std::pow(change, 2.) +
                                         2. * accel * limit * std::abs(remaining)) - change;
        const double desired = std::copysign(min(cap, braking), remaining);
        next += max(-change, min(change, desired - next));
    }
    const double dest = position + (speed + next) * .5 * dt;
    if (held && (std::abs(dest - target) < .05 || (dest - target) * (position - target) < 0.))
        return {target, 0., target_point};
    if (dest <= low || low == high) return {low, 0., lower_bound};
    if (dest >= high) return {high, 0., upper_bound};
    return {dest, next};
}

// The cursor can lie between samples after a body clips the landing.
// Never request a point after the final one. The ordinary hull sweep still
// decides whether the last few units can actually be traversed.
inline int next_sample(int current, int last) {
    return current >= last ? last : current + 1;
}

inline double floor_height(double a, double b, double c, double d, double x, double y) {
    return (1. - y) * ((1. - x) * a + x * b) + y * ((1. - x) * c + x * d);
}

inline bool in_view(double dx, double dy, double yaw, double half_fov) {
    if (!dx && !dy) return true;
    const double bearing = std::atan2(dy, dx) * (180. / 3.14159265358979323846);
    double delta = std::fmod(bearing - yaw + 180., 360.);
    if (delta < 0) delta += 360.;
    return std::abs(delta - 180.) <= half_fov + 1e-9;
}

// Test a segment in the smoke's ellipsoid space. Start and direction have
// already been scaled vertically. Clamp to the two endpoints of the sight line.
inline bool smoke_blocks(double a, double b, double c, double dx, double dy,
                         double dz, double radius) {
    if (radius <= 0.) return false;
    const double length = dx * dx + dy * dy + dz * dz;
    const double t = length ? max(0., min(1., -(a * dx + b * dy + c * dz) / length)) : 0.;
    return std::pow(a + t * dx, 2.) + std::pow(b + t * dy, 2.) +
           std::pow(c + t * dz, 2.) <= std::pow(radius, 2.);
}

inline double flash(double distance, double strength, double duration,
                    double falloff, double scale) {
    return max(0., (duration - falloff * distance * scale) * strength);
}

inline double between(double x, double x0, double y0, double x1, double y1) {
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0);
}

// The parameters below come from the versioned aim model and weapon table.
inline double acquisition(double gap, double distance, double b, double x, double y, double i) {
    const double a = std::log1p(min(53.14, std::abs(gap)) / 8.);
    const double d = std::log2(max(1., min(8., distance / 300.))) / 3.;
    return b + a * x + d * (y + i * a);
}

inline double adjust(double p, double offset) {
    if (offset == 0. || p <= 0. || p >= 1.) return p;
    return p / (p + (1. - p) * std::exp(-offset));
}

struct Damage { int hp, armor; };

inline Damage bullet(double base, double multiplier, double keep, double distance,
                     double ratio, double armor, bool protected_part) {
    const double amount = base * multiplier * std::pow(keep, distance / 500.);
    if (armor <= 0 || !protected_part) return {static_cast<int>(amount), 0};
    double hp = amount * ratio * .5;
    double vest = (amount - hp) * .5;
    if (vest > armor) {
        vest = armor;
        hp = amount - armor * 2.;
    }
    return {static_cast<int>(hp), static_cast<int>(vest)};
}

// Defuse continuity outranks seat order. A kit shortens the work, but
// never gives its holder priority over an existing defuser.
inline bool prefer_defuser(bool holding, int seat, bool incumbent_holding, int incumbent) {
    if (holding != incumbent_holding) return holding;
    return seat < incumbent;
}

struct Blast {
    double total = 0., weight = 0.;
    int count = 0;
    bool add(double distance, int value) {
        const double w = 1. / std::pow(distance, 2.);
        total += w * value;
        weight += w;
        return ++count == 4;
    }
    int loss(int fallback) const {
        return weight ? static_cast<int>(std::floor(total / weight + .5)) : fallback;
    }
};

inline int settle(int cash, int cap, bool won, int losses, bool objective,
                  bool planted_bonus, bool defuser) {
    const int loss_award = min(3400, 1400 + 500 * (losses - 1));
    int award = won ? (objective ? 3500 : 3250) : loss_award;
    if (planted_bonus) award += 600;
    if (defuser) award += 300;
    return min(cap, cash + award);
}
}  // namespace dust
