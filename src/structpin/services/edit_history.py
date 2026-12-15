"""تاریخچهٔ واگرد و بازگرد برای ویرایش مدل.

قواعد:
- یک گام فقط وقتی ثبت می‌شود که «تعریف مدل» تغییر کند. اجرای تحلیل (که فقط نتیجه‌ها را تغییر می‌دهد)
  گام واگرد نمی‌سازد؛ وضعیت کامل (با نتیجه‌ها) همان لحظه ذخیره می‌شود تا یک گام پس از تحلیل همان نتیجه را
  بازگرداند.
- هر گام وضعیت کامل پروژه (خروجی to_dict) را نگه می‌دارد، پس بازگرداندن یک گام، نتیجهٔ verified یا stale را
  همان‌طور که در آن لحظه بوده بازمی‌گرداند (fingerprint ها با تعریف بازگردانده‌شده مطابق‌اند).
- ثبت گام جدید مسیر بازگرد را پاک می‌کند. تاریخچه با باز کردن، ساختن یا واردسازی پروژهٔ جدید ریست می‌شود.
"""

from copy import deepcopy


class HistoryError(RuntimeError):
    pass


class EditHistory:
    def __init__(self, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("حد تاریخچه باید عدد صحیح مثبت باشد")
        self.limit = limit
        self._undo = []          # فهرست (وضعیت کامل) گام‌های قبلی
        self._redo = []          # فهرست (وضعیت کامل) گام‌های واگردانده‌شده
        self._definition = None  # تعریف مدل فعلی (برای تشخیص گام جدید)
        self._state = None       # وضعیت کامل فعلی

    # ---------- وضعیت ----------

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    @property
    def depth(self):
        return len(self._undo)

    def reset(self, state):
        """شروع تاریخچهٔ تازه از یک وضعیت (بعد از ساختن، باز کردن یا واردسازی)."""
        self._undo.clear()
        self._redo.clear()
        self._definition = deepcopy(state["definition"])
        self._state = deepcopy(state)

    def record(self, state):
        """ثبت وضعیت جدید پس از یک تغییر. برمی‌گرداند آیا گام واگرد جدید ساخته شد."""
        if self._state is None:
            self.reset(state)
            return False
        if state["definition"] == self._definition:
            # تغییر فقط در نتیجه‌ها (مثلاً تحلیل): وضعیت فعلی به‌روز می‌شود، گام ساخته نمی‌شود
            self._state = deepcopy(state)
            return False
        self._undo.append(self._state)
        if len(self._undo) > self.limit:
            del self._undo[0]
        self._redo.clear()
        self._definition = deepcopy(state["definition"])
        self._state = deepcopy(state)
        return True

    def undo(self):
        """بازگرداندن وضعیت قبلی؛ وضعیت فعلی به مسیر بازگرد می‌رود. برمی‌گرداند وضعیت مقصد."""
        if not self._undo:
            raise HistoryError("گامی برای واگرد وجود ندارد")
        self._redo.append(self._state)
        self._state = self._undo.pop()
        self._definition = deepcopy(self._state["definition"])
        return deepcopy(self._state)

    def redo(self):
        """بازگرداندن گام واگردانده‌شده. برمی‌گرداند وضعیت مقصد."""
        if not self._redo:
            raise HistoryError("گامی برای بازگرد وجود ندارد")
        self._undo.append(self._state)
        self._state = self._redo.pop()
        self._definition = deepcopy(self._state["definition"])
        return deepcopy(self._state)
