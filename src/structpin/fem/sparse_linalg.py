"""حل‌گر خطی پراکندهٔ متقارن معین مثبت (اختیاری؛ مسیر متراکم linalg.solve_dense دست‌نخورده است).

روش:
    1. مقیاس‌بندی قطری D = diag(1/√A_ii) برای بهبود شرط‌بندی.
    2. ترتیب‌دهی Reverse Cuthill–McKee برای کاهش پهنای نوار و پروفایل (envelope).
    3. تجزیهٔ Cholesky در ذخیرهٔ پروفایل (skyline) روی ماتریس ترتیب‌یافته.
    4. جایگشت معکوس و برگرداندن مقیاس.

بدون وابستگی خارجی (Pure Python). هزینه متناسب با پروفایل ماتریس است، نه n³.

تکینگی: اگر پیوت مقیاس‌شده از آستانهٔ نسبی کمتر باشد، SingularSystemError با اندیس اصلی DOF
(در دستگاه ورودی) گزارش می‌شود؛ هیچ جواب تقریبی بدون علامت تولید نمی‌شود.
"""

import math
from collections import deque

from structpin.fem.linalg import SingularSystemError

PIVOT_REL_TOL = 1e-12


def _rcm_order(adj):
    """ترتیب Reverse Cuthill–McKee برای گراف‌های ناهمبند."""
    n = len(adj)
    deg = [len(a) for a in adj]
    visited = [False] * n
    order = []
    for start in sorted(range(n), key=lambda v: deg[v]):
        if visited[start]:
            continue
        # شروع از گرهٔ شبه‌محیطی: کم‌درجه‌ترین گره در مؤلفه (بار اضافی ناچیز)
        root = start
        queue = deque([root])
        visited[root] = True
        comp = []
        while queue:
            v = queue.popleft()
            comp.append(v)
            for w in sorted(adj[v], key=lambda x: deg[x]):
                if not visited[w]:
                    visited[w] = True
                    queue.append(w)
        order.extend(comp)
    order.reverse()
    return order


class SparseCholesky:
    """تجزیهٔ Cholesky پروفایلی یک بار و حل‌های متعدد (برای مودال زیرفضا و حل‌های تکرارشونده)."""

    def __init__(self, rows):
        n = len(rows)
        self.n = n
        scale = []
        for i in range(n):
            aii = rows[i].get(i, 0.0)
            if not (math.isfinite(aii) and aii > 0.0):
                exc = SingularSystemError(f"پیوت قطری DOF {i} غیرمثبت است (A_ii = {aii!r})")
                exc.dof = i
                raise exc
            scale.append(1.0 / math.sqrt(aii))
        self.scale = scale
        adj = [[j for j in rows[i] if j != i] for i in range(n)]
        perm = _rcm_order(adj)
        inv = [0] * n
        for new, old in enumerate(perm):
            inv[old] = new
        self.perm = perm
        lower = [dict() for _ in range(n)]
        for old_i in range(n):
            i = inv[old_i]
            for old_j, v in rows[old_i].items():
                j = inv[old_j]
                if j <= i:
                    lower[i][j] = v * scale[old_i] * scale[old_j]
        first = [min(lower[i].keys()) if lower[i] else i for i in range(n)]
        for i in range(n):
            if first[i] > i:
                first[i] = i
        self.first = first
        L = []
        for i in range(n):
            fi = first[i]
            Li = [0.0] * (i - fi + 1)
            for j in range(fi, i + 1):
                fj = first[j]
                s = lower[i].get(j, 0.0)
                rowj = Li if j == i else L[j]      # سطر j هنوز در L نیست وقتی j = i
                for k in range(max(fi, fj), j):
                    s -= Li[k - fi] * rowj[k - fj]
                if j == i:
                    if not (math.isfinite(s) and s > PIVOT_REL_TOL):
                        exc = SingularSystemError(
                            f"تکینگی در حل پراکنده: پیوت مقیاس‌شده {s!r} در DOF اصلی {perm[i]} "
                            f"(آستانه {PIVOT_REL_TOL})"
                        )
                        exc.dof = perm[i]          # اندیس DOF در ورودی برای گزارش برچسب گره/مؤلفه
                        raise exc
                    Li[j - fi] = math.sqrt(s)
                else:
                    Li[j - fi] = s / L[j][j - fj]
            L.append(Li)
        self.L = L

    def solve(self, b):
        n = self.n
        if len(b) != n:
            raise ValueError("ابعاد بردار طرف راست با ماتریس سازگار نیست")
        perm, scale, first, L = self.perm, self.scale, self.first, self.L
        y = [scale[perm[i]] * b[perm[i]] for i in range(n)]
        for i in range(n):
            fi = first[i]
            s = y[i]
            for k in range(fi, i):
                s -= L[i][k - fi] * y[k]
            y[i] = s / L[i][i - fi]
        x = [0.0] * n
        for i in reversed(range(n)):
            fi = first[i]
            xi = y[i] / L[i][i - fi]
            x[i] = xi
            for k in range(fi, i):
                y[k] -= L[i][k - fi] * xi
        out = [0.0] * n
        for new, old in enumerate(perm):
            out[old] = x[new] * scale[old]
        if not all(math.isfinite(v) for v in out):
            raise SingularSystemError("جواب حل پراکنده متناهی نیست")
        return out


def sparse_matvec(rows, x):
    """y = A x برای ماتریس پراکنده با rows[i] = {j: A_ij}."""
    return [sum(v * x[j] for j, v in row.items()) for row in rows]


def solve_spd_sparse(rows, b):
    """حل A x = b برای A متقارن معین مثبت که با rows (لیست دیکشنری‌ها؛ rows[i][j] = A_ij) داده شده.

    rows باید هر دو مثلث را داشته باشد (A_ij و A_ji). بازگرداندن x به همان ترتیب ورودی.
    """
    if len(rows) == 0:
        return []
    if len(b) != len(rows):
        raise ValueError("ابعاد بردار طرف راست با ماتریس سازگار نیست")
    return SparseCholesky(rows).solve(b)
