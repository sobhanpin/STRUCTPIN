"""عنصر تیر-ستون فضایی: محورهای محلی، ماتریس سختی ۱۲×۱۲ و ماتریس تبدیل.

ترتیب درجات آزادی عنصر (۱۲ مؤلفه):
    گره i: u، v، w، θx، θy، θz     (اندیس‌های ۰ تا ۵)
    گره j: u، v، w، θx، θy، θz     (اندیس‌های ۶ تا ۱۱)
u، v، w جابه‌جایی در امتداد محورهای محلی x، y، z هستند.

قرارداد محورهای محلی:
    x: از گره i به گره j.
    z: مؤلفهٔ عمود بر x از بردار مرجع ref. پیش‌فرض: Z سراسری؛ برای عضو قائم: X سراسری.
    y = z × x، بنابراین (x, y, z) دستگاه راست‌گرد است.

قرارداد خمش و پیچش:
    صفحهٔ xy (v و θz) با Iz کار می‌کند.
    صفحهٔ xz (w و θy) با Iy کار می‌کند.
    θz = dv/dx و θy = -dw/dx (دستگاه راست‌گرد)، لذا جملات متقابل صفحهٔ xz منفی‌اند.
    پیچش (θx) با J و ثابت برشی G = E / (2(1+ν)) کار می‌کند.

این ماژول فقط از فهرست‌های پایتون استفاده می‌کند و وابستگی خارجی ندارد.
"""

import math

ELEMENT_DOF = 12
_PARALLEL_TOL = 1e-9


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(a):
    return math.sqrt(_dot(a, a))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def local_axes(p_i, p_j, ref=None):
    """بردارهای واحد محورهای محلی (x، y، z) به‌صورت مؤلفه‌های سراسری.

    Raises:
        ValueError: طول صفر، یا بردار مرجع صفر یا موازی محور عضو.
    """
    d = _sub(p_j, p_i)
    length = _norm(d)
    if length <= 0.0:
        raise ValueError("طول عضو صفر است")
    x = _scale(d, 1.0 / length)

    if ref is None:
        ref_vec = (0.0, 0.0, 1.0)
        w = _sub(ref_vec, _scale(x, _dot(ref_vec, x)))
        if _norm(w) <= _PARALLEL_TOL:
            # عضو قائم: بردار مرجع پیش‌فرض X سراسری است.
            ref_vec = (1.0, 0.0, 0.0)
            w = _sub(ref_vec, _scale(x, _dot(ref_vec, x)))
    else:
        ref_vec = tuple(float(c) for c in ref)
        ref_norm = _norm(ref_vec)
        if ref_norm <= 0.0:
            raise ValueError("بردار مرجع صفر است")
        w = _sub(ref_vec, _scale(x, _dot(ref_vec, x)))
        if _norm(w) <= _PARALLEL_TOL * ref_norm:
            raise ValueError("بردار مرجع موازی محور عضو است")

    z = _scale(w, 1.0 / _norm(w))
    y = _cross(z, x)
    return x, y, z


def transformation_matrix(axes):
    """ماتریس تبدیل ۱۲×۱۲: u_محلی = T · u_سراسری (بلوک قطری از چهار ماتریس ۳×۳)."""
    T = [[0.0] * ELEMENT_DOF for _ in range(ELEMENT_DOF)]
    for block in range(4):
        base = 3 * block
        for r in range(3):
            for c in range(3):
                T[base + r][base + c] = axes[r][c]
    return T


def matmul(A, B):
    p = len(B[0])
    return [
        [sum(A[i][k] * B[k][j] for k in range(len(B))) for j in range(p)]
        for i in range(len(A))
    ]


def transpose(A):
    return [list(row) for row in zip(*A)]


def matvec(A, v):
    return [sum(a * x for a, x in zip(row, v)) for row in A]


def _add_block(K, idx, block):
    for r, gr in enumerate(idx):
        for c, gc in enumerate(idx):
            K[gr][gc] += block[r][c]


def local_stiffness(E, G, A, Iy, Iz, J, L):
    """ماتریس سختی محلی ۱۲×۱۲ (Euler-Bernoulli با پیچش یکنواخت).

    Raises:
        ValueError: طول غیرمثبت.
    """
    if L <= 0.0:
        raise ValueError("طول عضو باید مثبت باشد")
    K = [[0.0] * ELEMENT_DOF for _ in range(ELEMENT_DOF)]

    ea = E * A / L
    _add_block(K, (0, 6), [[ea, -ea], [-ea, ea]])

    gj = G * J / L
    _add_block(K, (3, 9), [[gj, -gj], [-gj, gj]])

    # صفحهٔ xy: (v_i, θz_i, v_j, θz_j) با Iz
    eiz = E * Iz
    a, b, c, d = 12.0 * eiz / L**3, 6.0 * eiz / L**2, 4.0 * eiz / L, 2.0 * eiz / L
    _add_block(K, (1, 5, 7, 11), [[a, b, -a, b], [b, c, -b, d], [-a, -b, a, -b], [b, d, -b, c]])

    # صفحهٔ xz: (w_i, θy_i, w_j, θy_j) با Iy؛ جملات متقابل منفی‌اند زیرا θy = -dw/dx
    eiy = E * Iy
    a, b, c, d = 12.0 * eiy / L**3, 6.0 * eiy / L**2, 4.0 * eiy / L, 2.0 * eiy / L
    _add_block(K, (2, 4, 8, 10), [[a, -b, -a, -b], [-b, c, b, d], [-a, b, a, b], [-b, d, b, c]])
    return K


def global_stiffness(kl, T):
    """K_سراسری = Tᵀ · K_محلی · T."""
    return matmul(transpose(T), matmul(kl, T))
