# Numeric primitives shared by the CPython referee modules.
cdef extern from "mechanics.hpp" namespace "dust":
    cdef cppclass Waypoint:
        double cost
        int node
    cdef cppclass Frontier:
        Frontier() except +
        void push(double, double, int) except +
        bint empty() noexcept
        Waypoint pop() noexcept
    cdef cppclass Interval:
        Interval() noexcept
        double start
        double end
        bint clip(double, double, double, double, double) noexcept
    cdef enum Endpoint:
        free_motion
        target_point
        lower_bound
        upper_bound
    cdef cppclass Step:
        Endpoint snap
        double position
        double speed
    Step along(double, double, double, int, double, double, double, double, double, double) noexcept
    Step lateral(double, double, bint, double, double, double, double, double, double,
                 double, double, double) noexcept
    int next_sample(int, int) noexcept
    double floor_height(double, double, double, double, double, double) noexcept
    bint in_view(double, double, double, double) noexcept
    bint smoke_blocks(double, double, double, double, double, double, double) noexcept
    double flash(double, double, double, double, double) noexcept
    double between(double, double, double, double, double) noexcept
    double acquisition(double, double, double, double, double, double) noexcept
    double adjust(double, double) noexcept
    cdef cppclass Damage:
        int hp
        int armor
    Damage bullet(double, double, double, double, double, double, bint) noexcept
    bint prefer_defuser(bint, int, bint, int) noexcept
    cdef cppclass Blast:
        Blast() noexcept
        bint add(double, int) noexcept
        int loss(int) noexcept
    int settle(int, int, bint, int, bint, bint, bint) noexcept
