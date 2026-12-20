"""Shape-preserving, piecewise cubic interpolation on a linear game-count axis."""


def cubic_segments(xs, ys):
    """Cubic Bézier controls for PCHIP between adjacent measurements only."""
    if len(xs) != len(ys) or len(xs) < 3 or any(a >= b for a, b in zip(xs, xs[1:])):
        raise ValueError("Expected matching measurements at increasing training sizes")
    h = [b-a for a,b in zip(xs,xs[1:])]
    d = [(b-a)/step for a,b,step in zip(ys,ys[1:],h)]

    def end(a, b, u, v):
        m = ((2*a+b)*u-a*v)/(a+b)
        if m*u <= 0:
            return 0
        if u*v < 0 and abs(m) > 3*abs(u):
            return 3*u
        return m

    slopes = [end(h[0], h[1], d[0], d[1])]
    for i in range(1, len(d)):
        left, right = d[i-1], d[i]
        w1, w2 = 2*h[i]+h[i-1], h[i]+2*h[i-1]
        slopes.append(0 if left*right <= 0 else (w1+w2)/(w1/left+w2/right))
    slopes.append(end(h[-1], h[-2], d[-1], d[-2]))
    for i, step in enumerate(h):
        dx = step/3
        yield (xs[i]+dx, ys[i]+slopes[i]*dx, xs[i+1]-dx, ys[i+1]-slopes[i+1]*dx,
               xs[i+1], ys[i+1])
