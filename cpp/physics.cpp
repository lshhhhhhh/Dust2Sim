// 25 ms movement kernels. Keep the reference operation order and binary64
// boundaries: a different endpoint can change the next sight line and RNG draws.
#include <pybind11/pybind11.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <queue>
#include <vector>

namespace py = pybind11;
namespace {
using Vec = std::array<double, 3>;
using std::max;
using std::min;

Vec xyz(py::handle point) {
    auto p = py::reinterpret_borrow<py::sequence>(point);
    return {p[0].cast<double>(), p[1].cast<double>(), p[2].cast<double>()};
}

py::tuple point(const Vec &v) { return py::make_tuple(v[0], v[1], v[2]); }

py::tuple interpolate(py::handle start, py::handle end, double t) {
    Vec p = xyz(start), q = xyz(end);
    for (int k = 0; k < 3; ++k) p[k] += (q[k] - p[k]) * t;
    return point(p);
}

Vec travel(Vec p, const Vec &v, double dt) {
    for (int k = 0; k < 3; ++k) p[k] += v[k] * dt;
    return p;
}

struct Body {
    py::object seat, start;
    Vec p, end, v;
};

struct Hit {
    size_t left, right;
    unsigned axes;
};

bool separated(const Body &a, const Body &b, int k, double extent) {
    return min(a.p[k], a.end[k]) - max(b.p[k], b.end[k]) >= extent ||
           min(b.p[k], b.end[k]) - max(a.p[k], a.end[k]) >= extent;
}

// contacts.first_contact. Tied entry faces are clipped together, including
// when two already-overlapping players are approaching on the tightest axis.
unsigned entry(const Body &a, const Body &b, const Vec &extent, double eps,
               double duration, double &at) {
    double enter = -std::numeric_limits<double>::infinity(), leave = -enter;
    unsigned axes = 0;
    Vec gaps{}, closing{};
    for (int k = 0; k < 3; ++k) {
        double s = a.p[k] - b.p[k], v = a.v[k] - b.v[k];
        gaps[k] = std::abs(s) - extent[k];
        closing[k] = s * v;
        if (std::abs(v) < eps) {
            if (std::abs(s) >= extent[k] - eps) return 0;
            continue;
        }
        double lo = (-extent[k] - s) / v, hi = (extent[k] - s) / v;
        if (lo > hi) std::swap(lo, hi);
        if (lo > enter + eps) {
            enter = lo;
            axes = 1u << k;
        } else if (std::abs(lo - enter) <= eps) {
            axes |= 1u << k;
        }
        leave = min(leave, hi);
    }
    at = max(0., enter);
    if (leave <= at + eps || enter >= duration) return 0;
    if (enter < -eps) {
        double gap = max({gaps[0], gaps[1], gaps[2]});
        axes = 0;
        for (int k = 0; k < 3; ++k)
            if (gaps[k] >= gap - eps && closing[k] < -eps) axes |= 1u << k;
    }
    return axes;
}

py::dict solve(py::object starts, py::object ends, py::iterable alive, py::function allow,
               double width, double height, double eps, py::object dist) {
    const Vec extent{width, width, height};
    std::vector<Body> bodies;
    bodies.reserve(10);
    for (auto id : alive) {
        py::object start = starts[id];
        Vec p = xyz(start), end = xyz(ends[id]);
        Vec v{end[0] - p[0], end[1] - p[1], end[2] - p[2]};
        bodies.push_back({py::reinterpret_borrow<py::object>(id), start, p, end, v});
    }
    auto rise = [&](const Body &b) {
        // Use the same compensated math.dist as the Python reference.
        return dist(py::make_tuple(b.p[0], b.p[1]),
                    py::make_tuple(b.end[0], b.end[1])).cast<double>();
    };
    std::vector<std::pair<size_t, size_t>> pairs;
    for (size_t i = 0; i < bodies.size(); ++i) {
        for (size_t j = i + 1; j < bodies.size(); ++j) {
            const auto &a = bodies[i], &b = bodies[j];
            if ((a.p == a.end && b.p == b.end) ||
                separated(a, b, 0, width) || separated(a, b, 1, width)) continue;
            if (separated(a, b, 2, height) &&
                separated(a, b, 2, height + (rise(a) + rise(b)))) continue;
            pairs.emplace_back(i, j);
        }
    }
    py::dict paths;
    if (pairs.empty()) return paths;
    std::vector<Hit> hits;
    double now = 0.;
    while (now < 1.) {
        double first = 1. - now;
        hits.clear();
        for (auto [i, j] : pairs) {
            double t;
            unsigned axes = entry(bodies[i], bodies[j], extent, eps, 1. - now, t);
            if (!axes) continue;
            if (t < first - eps) {
                first = t;
                hits.clear();
            }
            if (t <= first + eps) hits.push_back({i, j, axes});
        }
        if (hits.empty()) break;
        if (first) for (auto &b : bodies) b.p = travel(b.p, b.v, first);
        now += first;
        bool changed = false;
        auto clip = [&](Body &b, Vec next, unsigned axes) {
            if (next == b.v) return;
            auto pos = point(b.p);
            if (next != Vec{}) {
                double remaining = 1. - now;
                auto permitted = allow(b.seat, pos, point(travel(b.p, next, remaining)));
                if (!py::bool_(permitted)) {
                    next = {};
                } else if (py::isinstance<py::tuple>(permitted) && !(axes & 4)) {
                    next[2] = (next[0] || next[1]) ?
                        (permitted.cast<py::tuple>()[2].cast<double>() - b.p[2]) / remaining : 0.;
                }
            }
            if (!paths.contains(b.seat)) {
                py::list path;
                path.append(py::make_tuple(0., b.start, point(b.v)));
                paths[b.seat] = path;
            }
            paths[b.seat].cast<py::list>().append(py::make_tuple(now, pos, point(next)));
            b.v = next;
            changed = true;
        };
        // Preserve itertools.combinations order, including cascading contacts.
        for (auto [i, j, axes] : hits) {
            auto &a = bodies[i], &b = bodies[j];
            Vec va = a.v, vb = b.v;
            for (int k = 0; k < 3; ++k) {
                if (!(axes & (1u << k)) || (a.p[k] - b.p[k]) * (va[k] - vb[k]) >= 0.) continue;
                va[k] = vb[k] = max(min(va[k], vb[k]), min(0., max(va[k], vb[k])));
            }
            clip(a, va, axes);
            clip(b, vb, axes);
        }
        if (!changed) {
            PyErr_SetString(PyExc_ArithmeticError, "unresolved inward hull contact");
            throw py::error_already_set();
        }
    }
    return paths;
}

// Expose the same narrow-phase test for tools querying a single pair.
py::object first_contact(py::object a, py::object va, py::object b, py::object vb,
                         double duration, double width, double height, double eps) {
    Body left{{}, a, xyz(a), {}, xyz(va)}, right{{}, b, xyz(b), {}, xyz(vb)};
    double when;
    unsigned mask = entry(left, right, {width, width, height}, eps, duration, when);
    if (!mask) return py::none();
    py::list axes;
    for (int k = 0; k < 3; ++k) if (mask & (1u << k)) axes.append(k);
    return py::make_tuple(when, axes);
}

// Reverse Dijkstra on the existing graph, including any dynamically added
// edges. Bots can iterate over the returned dicts, so keep discovery order.
py::tuple routing(py::list reverse, size_t goal) {
    using Item = std::pair<double, size_t>;
    std::priority_queue<Item, std::vector<Item>, std::greater<Item>> queue;
    std::vector<double> distance(reverse.size(), std::numeric_limits<double>::infinity());
    std::vector<size_t> toward(reverse.size()), order{goal};
    distance.at(goal) = 0.;
    toward[goal] = goal;
    queue.emplace(0., goal);
    while (!queue.empty()) {
        auto [cost, node] = queue.top();
        queue.pop();
        if (cost != distance[node]) continue;
        // Read the live adjacency lists without converting the 70k edges
        // into temporary Python objects or keeping a second, stale graph.
        auto links = reverse[node].cast<py::list>();
        for (Py_ssize_t j = 0; j < PyList_GET_SIZE(links.ptr()); ++j) {
            PyObject *pair = PyList_GET_ITEM(links.ptr(), j);
            if (!PyTuple_Check(pair) || PyTuple_GET_SIZE(pair) != 2)
                throw py::value_error("Expected (source, distance) in reverse graph");
            size_t src = PyLong_AsSize_t(PyTuple_GET_ITEM(pair, 0));
            double length = PyFloat_AsDouble(PyTuple_GET_ITEM(pair, 1));
            if (PyErr_Occurred()) throw py::error_already_set();
            double total = cost + length;
            if (total < distance.at(src)) {
                if (std::isinf(distance[src])) order.push_back(src);
                distance[src] = total;
                toward[src] = node;
                queue.emplace(total, src);
            }
        }
    }
    py::dict directions, costs;
    for (size_t i : order) {
        py::int_ key(i);
        directions[key] = toward[i];
        costs[key] = distance[i];
    }
    return py::make_tuple(directions, costs);
}
}

PYBIND11_MODULE(_dust2sim_physics, m) {
    m.attr("__version__") = DUST2SIM_VERSION;
    m.def("interpolate", &interpolate);
    m.def("first_contact", &first_contact);
    m.def("routing", &routing);
    m.def("solve", &solve);
}
