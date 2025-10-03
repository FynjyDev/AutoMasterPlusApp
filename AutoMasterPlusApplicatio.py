import sqlite3
import re
from datetime import datetime, timedelta, date
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, Tuple, List

DB_FILE = "avtomaster.db"
PHONE_RE = re.compile(r"^\+?\d{10,15}$")

class Database:
    def __init__(self, path: str = DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    def init_schema(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                price REAL NOT NULL CHECK(price >= 0),
                duration_min INTEGER NOT NULL CHECK(duration_min > 0),
                active INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                service_id INTEGER NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'planned',
                total_price REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
                FOREIGN KEY (service_id) REFERENCES services(id)
            );
            """
        )
        self.conn.commit()

    def execute(self, sql: str, params: Tuple = ()):
        cur = self.conn.cursor()
        cur.execute(sql, params)
        self.conn.commit()
        return cur

    def query(self, sql: str, params: Tuple = ()): 
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall()

class ServiceRepo:
    def __init__(self, db: Database):
        self.db = db

    def add(self, name: str, price: float, duration_min: int, active: bool = True) -> int:
        if not name.strip():
            raise ValueError("Название услуги не может быть пустым.")
        if price < 0:
            raise ValueError("Цена не может быть отрицательной.")
        if duration_min <= 0:
            raise ValueError("Длительность должна быть > 0.")
        cur = self.db.execute(
            "INSERT INTO services(name, price, duration_min, active) VALUES (?, ?, ?, ?)",
            (name.strip(), float(price), int(duration_min), 1 if active else 0)
        )
        return cur.lastrowid

    def update(self, service_id: int, name: str, price: float, duration_min: int, active: bool) -> None:
        self.db.execute(
            "UPDATE services SET name=?, price=?, duration_min=?, active=? WHERE id=?",
            (name.strip(), float(price), int(duration_min), 1 if active else 0, service_id)
        )

    def set_active(self, service_id: int, active: bool) -> None:
        self.db.execute("UPDATE services SET active=? WHERE id=?", (1 if active else 0, service_id))

    def list_all(self, only_active: bool = False, q: str = "") -> List[sqlite3.Row]:
        if only_active:
            return self.db.query(
                "SELECT id, name, price, duration_min, active FROM services "
                "WHERE active=1 AND name LIKE ? ORDER BY name",
                (f"%{q.strip()}%",)
            )
        return self.db.query(
            "SELECT id, name, price, duration_min, active FROM services "
            "WHERE name LIKE ? ORDER BY active DESC, name",
            (f"%{q.strip()}%",)
        )

    def get(self, service_id: int) -> Optional[sqlite3.Row]:
        rows = self.db.query("SELECT id, name, price, duration_min, active FROM services WHERE id=?", (service_id,))
        return rows[0] if rows else None

class ClientRepo:
    def __init__(self, db: Database):
        self.db = db

    def add(self, full_name: str, phone: str) -> int:
        full_name = full_name.strip()
        phone = phone.strip()
        if not full_name:
            raise ValueError("ФИО не может быть пустым.")
        if not valid_phone(phone):
            raise ValueError("Неверный формат телефона (+79991234567).")
        cur = self.db.execute("INSERT INTO clients(full_name, phone) VALUES (?, ?)", (full_name, phone))
        return cur.lastrowid

    def update(self, client_id: int, full_name: str, phone: str) -> None:
        full_name = full_name.strip()
        phone = phone.strip()
        if not full_name:
            raise ValueError("ФИО не может быть пустым.")
        if not valid_phone(phone):
            raise ValueError("Неверный формат телефона.")
        self.db.execute("UPDATE clients SET full_name=?, phone=? WHERE id=?", (full_name, phone, client_id))

    def list_all(self, q: str = "") -> List[sqlite3.Row]:
        q = q.strip()
        return self.db.query(
            "SELECT id, full_name, phone, created_at FROM clients "
            "WHERE full_name LIKE ? OR phone LIKE ? ORDER BY created_at DESC",
            (f"%{q}%", f"%{q}%")
        )

    def get(self, client_id: int) -> Optional[sqlite3.Row]:
        rows = self.db.query("SELECT id, full_name, phone, created_at FROM clients WHERE id=?", (client_id,))
        return rows[0] if rows else None

class BookingRepo:
    def __init__(self, db: Database):
        self.db = db

    def create(self, client_id: int, service_id: int, start_at: datetime, end_at: datetime, total_price: float) -> int:
        cur = self.db.execute(
            "INSERT INTO bookings(client_id, service_id, start_at, end_at, total_price) VALUES (?, ?, ?, ?, ?)",
            (client_id, service_id, start_at.strftime("%Y-%m-%d %H:%M:%S"), end_at.strftime("%Y-%m-%d %H:%M:%S"), total_price)
        )
        return cur.lastrowid

    def list_range(self, date_from: date, date_to: date) -> List[sqlite3.Row]:
        start = datetime.combine(date_from, datetime.min.time()).strftime("%Y-%m-%d %H:%M:%S")
        end = datetime.combine(date_to, datetime.max.time()).strftime("%Y-%m-%d %H:%M:%S")
        return self.db.query(
            "SELECT b.id, c.full_name, s.name, b.start_at, b.end_at, b.status, b.total_price "
            "FROM bookings b "
            "JOIN clients c ON c.id=b.client_id "
            "JOIN services s ON s.id=b.service_id "
            "WHERE b.start_at BETWEEN ? AND ? "
            "ORDER BY b.start_at",
            (start, end)
        )

    def overlapping_count(self, start_at: datetime, end_at: datetime, exclude_booking_id: Optional[int] = None) -> int:
        sql = (
            "SELECT COUNT(*) FROM bookings WHERE status IN ('planned','confirmed') "
            "AND start_at < ? AND end_at > ?"
        )
        params = [end_at.strftime("%Y-%m-%d %H:%M:%S"), start_at.strftime("%Y-%m-%d %H:%M:%S")]
        if exclude_booking_id:
            sql += " AND id != ?"
            params.append(exclude_booking_id)
        rows = self.db.query(sql, tuple(params))
        return rows[0][0]

    def set_status(self, booking_id: int, status: str) -> None:
        if status not in ("planned", "confirmed", "cancelled"):
            raise ValueError("Недопустимый статус.")
        self.db.execute("UPDATE bookings SET status=? WHERE id=?", (status, booking_id))

class BookingService:
    def __init__(self, svc_repo: ServiceRepo, cli_repo: ClientRepo, bk_repo: BookingRepo):
        self.svc_repo = svc_repo
        self.cli_repo = cli_repo
        self.bk_repo = bk_repo

    def create_booking(self, client_id: int, service_id: int, start_at: datetime) -> int:
        svc = self.svc_repo.get(service_id)
        if not svc:
            raise ValueError("Услуга не найдена.")
        if not self.cli_repo.get(client_id):
            raise ValueError("Клиент не найден.")
        if not bool(svc[4]):
            raise ValueError("Услуга неактивна и недоступна для записи.")
        duration = int(svc[3])
        end_at = start_at + timedelta(minutes=duration)
        if end_at <= start_at:
            raise ValueError("Неверная длительность услуги.")
        if self.bk_repo.overlapping_count(start_at, end_at) > 0:
            raise ValueError("Выбранное время занято. Выберите другой слот.")
        total_price = float(svc[2])
        return self.bk_repo.create(client_id, service_id, start_at, end_at, total_price)

def valid_phone(phone: str) -> bool:
    return bool(PHONE_RE.match(phone.strip()))

def parse_dt(date_str: str, time_str: str) -> datetime:
    return datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")

class ServicesTab(ttk.Frame):
    def __init__(self, parent, svc_repo: ServiceRepo, on_change=None):
        super().__init__(parent)
        self.svc_repo = svc_repo
        self.on_change = on_change
        self.svc_id: Optional[int] = None
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self); top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Поиск:").pack(side="left")
        self.search_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.search_var, width=40).pack(side="left", padx=6)
        ttk.Button(top, text="Найти", command=self.refresh).pack(side="left")
        ttk.Button(top, text="Сброс", command=lambda: self._reset_and_refresh(self.search_var, self.refresh)).pack(side="left", padx=4)
        mid = ttk.Frame(self); mid.pack(fill="both", expand=True, padx=10, pady=8)
        cols = ("id","name","price","duration","active")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=12)
        for c, t in zip(cols, ("ID","Название","Цена","Длит., мин","Активна")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=120 if c!="name" else 280)
        self.tree.pack(side="left", fill="both", expand=True)
        ttk.Scrollbar(mid, command=self.tree.yview).pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=lambda *a: None)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        right = ttk.Frame(self); right.pack(fill="x", padx=10, pady=8)
        self.var_name = tk.StringVar()
        self.var_price = tk.StringVar()
        self.var_duration = tk.StringVar()
        self.var_active = tk.BooleanVar(value=True)
        grid = ttk.Frame(right); grid.pack()
        ttk.Label(grid, text="Название:").grid(row=0, column=0, sticky="e", padx=4, pady=2)
        ttk.Entry(grid, textvariable=self.var_name, width=40).grid(row=0, column=1, padx=4, pady=2)
        ttk.Label(grid, text="Цена:").grid(row=1, column=0, sticky="e", padx=4, pady=2)
        ttk.Entry(grid, textvariable=self.var_price, width=20).grid(row=1, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(grid, text="Длительность (мин):").grid(row=2, column=0, sticky="e", padx=4, pady=2)
        ttk.Entry(grid, textvariable=self.var_duration, width=20).grid(row=2, column=1, sticky="w", padx=4, pady=2)
        ttk.Checkbutton(grid, text="Активна", variable=self.var_active).grid(row=3, column=1, sticky="w", padx=4, pady=2)
        btns = ttk.Frame(right); btns.pack(pady=6)
        ttk.Button(btns, text="Добавить", command=self.add).pack(side="left", padx=3)
        ttk.Button(btns, text="Сохранить изменения", command=self.update).pack(side="left", padx=3)
        ttk.Button(btns, text="Сделать активной/неактивной", command=self.toggle_active).pack(side="left", padx=3)
        ttk.Button(btns, text="Очистить", command=self.clear_form).pack(side="left", padx=3)

    def refresh(self):
        q = self.search_var.get()
        self.tree.delete(*self.tree.get_children())
        for row in self.svc_repo.list_all(only_active=False, q=q):
            rid, name, price, dur, active = row
            self.tree.insert("", "end", values=(rid, name, price, dur, "Да" if active else "Нет"))
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    def _on_select(self, _):
        sel = self.tree.selection()
        if not sel:
            return
        rid, name, price, dur, active = self.tree.item(sel[0])['values']
        self.svc_id = int(rid)
        self.var_name.set(name)
        self.var_price.set(str(price))
        self.var_duration.set(str(dur))
        self.var_active.set(True if active == 'Да' else False)

    def add(self):
        try:
            self.svc_repo.add(self.var_name.get(), float(self.var_price.get()), int(self.var_duration.get()), self.var_active.get())
            self.clear_form()
            self.refresh()
            messagebox.showinfo("Успех", "Услуга добавлена.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def update(self):
        if not self.svc_id:
            messagebox.showwarning("Внимание", "Выберите услугу.")
            return
        try:
            self.svc_repo.update(self.svc_id, self.var_name.get(), float(self.var_price.get()), int(self.var_duration.get()), self.var_active.get())
            self.refresh()
            messagebox.showinfo("Успех", "Изменения сохранены.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def toggle_active(self):
        if not self.svc_id:
            messagebox.showwarning("Внимание", "Выберите услугу.")
            return
        try:
            current = self.var_active.get()
            self.svc_repo.set_active(self.svc_id, not current)
            self.var_active.set(not current)
            self.refresh()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def clear_form(self):
        self.svc_id = None
        self.var_name.set("")
        self.var_price.set("")
        self.var_duration.set("")
        self.var_active.set(True)

    @staticmethod
    def _reset_and_refresh(var: tk.StringVar, refresh_cb):
        var.set("")
        refresh_cb()

class ClientsTab(ttk.Frame):
    def __init__(self, parent, cli_repo: ClientRepo, on_change=None):
        super().__init__(parent)
        self.cli_repo = cli_repo
        self.on_change = on_change
        self.cli_id: Optional[int] = None
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self); top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Поиск (ФИО/телефон):").pack(side="left")
        self.search_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.search_var, width=40).pack(side="left", padx=6)
        ttk.Button(top, text="Найти", command=self.refresh).pack(side="left")
        ttk.Button(top, text="Сброс", command=lambda: self._reset_and_refresh(self.search_var, self.refresh)).pack(side="left", padx=4)
        mid = ttk.Frame(self); mid.pack(fill="both", expand=True, padx=10, pady=8)
        cols = ("id","full_name","phone","created_at")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=12)
        headers = ("ID","ФИО","Телефон","Создан")
        widths = (80, 280, 160, 180)
        for c, h, w in zip(cols, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w)
        self.tree.pack(side="left", fill="both", expand=True)
        ttk.Scrollbar(mid, command=self.tree.yview).pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        right = ttk.Frame(self); right.pack(fill="x", padx=10, pady=8)
        self.var_name = tk.StringVar()
        self.var_phone = tk.StringVar()
        grid = ttk.Frame(right); grid.pack()
        ttk.Label(grid, text="ФИО:").grid(row=0, column=0, sticky="e", padx=4, pady=2)
        ttk.Entry(grid, textvariable=self.var_name, width=40).grid(row=0, column=1, padx=4, pady=2)
        ttk.Label(grid, text="Телефон:").grid(row=1, column=0, sticky="e", padx=4, pady=2)
        ttk.Entry(grid, textvariable=self.var_phone, width=20).grid(row=1, column=1, sticky="w", padx=4, pady=2)
        btns = ttk.Frame(right); btns.pack(pady=6)
        ttk.Button(btns, text="Добавить", command=self.add).pack(side="left", padx=3)
        ttk.Button(btns, text="Сохранить изменения", command=self.update).pack(side="left", padx=3)
        ttk.Button(btns, text="Очистить", command=self.clear_form).pack(side="left", padx=3)

    def refresh(self):
        q = self.search_var.get()
        self.tree.delete(*self.tree.get_children())
        for row in self.cli_repo.list_all(q=q):
            self.tree.insert("", "end",  values=tuple(row))
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    def _on_select(self, _):
        sel = self.tree.selection()
        if not sel:
            return
        rid, fn, phone, created = self.tree.item(sel[0])['values']
        self.cli_id = int(rid)
        self.var_name.set(fn)
        self.var_phone.set(phone)

    def add(self):
        try:
            self.cli_repo.add(self.var_name.get(), self.var_phone.get())
            self.clear_form()
            self.refresh()
            messagebox.showinfo("Успех", "Клиент добавлен.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def update(self):
        if not self.cli_id:
            messagebox.showwarning("Внимание", "Выберите клиента.")
            return
        try:
            self.cli_repo.update(self.cli_id, self.var_name.get(), self.var_phone.get())
            self.refresh()
            messagebox.showinfo("Успех", "Изменения сохранены.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def clear_form(self):
        self.cli_id = None
        self.var_name.set("")
        self.var_phone.set("")

    @staticmethod
    def _reset_and_refresh(var: tk.StringVar, refresh_cb):
        var.set("")
        refresh_cb()

class BookingTab(tk.Frame):
    def __init__(self, parent, cli_repo: ClientRepo, svc_repo: ServiceRepo, booking_service: BookingService, on_new_booking=None):
        super().__init__(parent)
        self.cli_repo = cli_repo
        self.svc_repo = svc_repo
        self.booking_service = booking_service
        self.on_new_booking = on_new_booking
        self._build()
        self._refresh_sources()

    def _build(self):
        form = tk.Frame(self, bg=self["bg"])
        form.place(relx=0.5, rely=0.5, anchor="center")

        self.lbl_info = tk.Label(form, text="Создание записи", fg="#3c3f41", bg=self["bg"])
        self.lbl_info.grid(row=0, column=0, columnspan=2, pady=5)

        tk.Label(form, text="Клиент:", bg=self["bg"]).grid(row=1, column=0, sticky="e", padx=10, pady=5)
        self.cb_client = ttk.Combobox(form, values=[], state="readonly", width=36)
        self.cb_client.grid(row=1, column=1, padx=10, pady=5)

        tk.Label(form, text="Услуга:", bg=self["bg"]).grid(row=1, column=0, sticky="e", padx=10, pady=5)
        self.cb_service = ttk.Combobox(form, values=[], state="readonly", width=36)
        self.cb_service.grid(row=2, column=1, padx=10, pady=5)

        tk.Label(form, text="Дата (YYYY-MM-DD):", bg=self["bg"]).grid(row=2, column=0, sticky="e", padx=10, pady=5)
        self.var_date = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        tk.Entry(form, textvariable=self.var_date, width=20).grid(row=3, column=1, sticky="w", padx=10, pady=5)

        tk.Label(form, text="Время (HH:MM):", bg=self["bg"]).grid(row=4, column=0, sticky="e", padx=10, pady=5)
        self.var_time = tk.StringVar(value="10:00")
        tk.Entry(form, textvariable=self.var_time, width=20).grid(row=4, column=1, sticky="w", padx=10, pady=5)

        self.btn_add = ttk.Button(form, text="Создать запись", command=self.create_booking)
        self.btn_add.grid(row=5, column=0, columnspan=2, pady=15)
        
        self.lbl_info = tk.Label(form, text="", fg="#006400", bg=self["bg"])
        self.lbl_info.grid(row=6, column=0, columnspan=2, pady=5)

    def _refresh_sources(self):
        clients = self.cli_repo.list_all()
        self.cb_client['values'] = [f"{r[0]} — {r[1]} ({r[2]})" for r in clients]
        services = self.svc_repo.list_all(only_active=True)
        self.cb_service['values'] = [f"{r[0]} — {r[1]} | {int(r[3])} мин | {float(r[2])} ₽" for r in services]

    def create_booking(self):
        try:
            if not self.cb_client.get() or not self.cb_service.get():
                raise ValueError("Выберите клиента и услугу.")
            client_id = int(self.cb_client.get().split(" — ")[0])
            service_id = int(self.cb_service.get().split(" — ")[0])
            dt = parse_dt(self.var_date.get().strip(), self.var_time.get().strip())
            bid = self.booking_service.create_booking(client_id, service_id, dt)
            self.lbl_info.config(text=f"Запись создана (ID: {bid}).")
            messagebox.showinfo("Успех", f"Создана запись ID {bid}.")
            if self.on_new_booking:
                try:
                    self.on_new_booking()
                except Exception:
                    pass
        except Exception as e:
            messagebox.showerror("Ошибка записи", str(e))

class AppointmentsTab(ttk.Frame):
    def __init__(self, parent, bk_repo: BookingRepo):
        super().__init__(parent)
        self.bk_repo = bk_repo
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self); top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Период с:").pack(side="left")
        self.var_from = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(top, textvariable=self.var_from, width=12).pack(side="left", padx=4)
        ttk.Label(top, text="по:").pack(side="left")
        self.var_to = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(top, textvariable=self.var_to, width=12).pack(side="left", padx=4)
        ttk.Button(top, text="Показать", command=self.refresh).pack(side="left", padx=6)
        ttk.Button(top, text="Сегодня", command=lambda: self._quick_range(0)).pack(side="left", padx=3)
        ttk.Button(top, text="Неделя", command=lambda: self._quick_range(7)).pack(side="left", padx=3)
        ttk.Button(top, text="Месяц", command=lambda: self._quick_range(30)).pack(side="left", padx=3)
        mid = ttk.Frame(self); mid.pack(fill="both", expand=True, padx=10, pady=8)
        cols = ("id","client","service","start","end","status","price")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=14)
        headers = ("ID","Клиент","Услуга","Начало","Окончание","Статус","Цена")
        widths = (60, 220, 200, 140, 140, 100, 80)
        for c, h, w in zip(cols, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w)
        self.tree.pack(side="left", fill="both", expand=True)
        ttk.Scrollbar(mid, command=self.tree.yview).pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        bottom = ttk.Frame(self); bottom.pack(fill="x", padx=10, pady=8)
        ttk.Button(bottom, text="Подтвердить", command=lambda: self._update_status("confirmed")).pack(side="left", padx=4)
        ttk.Button(bottom, text="Отменить", command=lambda: self._update_status("cancelled")).pack(side="left", padx=4)

    def _quick_range(self, days: int):
        start = date.today()
        end = start if days == 0 else start + timedelta(days=days)
        self.var_from.set(start.strftime("%Y-%m-%d"))
        self.var_to.set(end.strftime("%Y-%m-%d"))
        self.refresh()

    def refresh(self):
        try:
            df = datetime.strptime(self.var_from.get(), "%Y-%m-%d").date()
            dt = datetime.strptime(self.var_to.get(), "%Y-%m-%d").date()
        except Exception:
            messagebox.showerror("Ошибка", "Дата должна быть в формате YYYY-MM-DD.")
            return
        self.tree.delete(*self.tree.get_children())
        for row in self.bk_repo.list_range(df, dt):
            self.tree.insert("", "end",  values=tuple(row))

    def _on_select(self, _):
        pass

    def _update_status(self, status: str):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Внимание", "Выберите запись.")
            return
        bid = int(self.tree.item(sel[0])['values'][0])
        try:
            self.bk_repo.set_status(bid, status)
            self.refresh()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

class AvtoMasterApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("<<АвтоМастер>> Плюс")
        self.geometry("980x640")
        self.db = Database()
        self.svc_repo = ServiceRepo(self.db)
        self.cli_repo = ClientRepo(self.db)
        self.bk_repo = BookingRepo(self.db)
        self.booking_service = BookingService(self.svc_repo, self.cli_repo, self.bk_repo)
        self._seed_services_once()
        self._refresh_booking_sources()
        
        style = ttk.Style()
        style.theme_use("default")
        
        #BUTTONS
        style.configure("TButton", background="#3c3f41", foreground="white", padding=6)
        style.map("TButton", background=[("active", "#007acc")])
        
        #CUSTOM HEADER
        title_bar = tk.Frame(self, bg="#1e1e1e", relief="flat", height=30)
        title_bar.pack(side="top", fill="x")

        title_label = tk.Label(
        title_bar,
        text="АвтоМастер Плюс",
        bg="#1e1e1e",
        fg="white",
        font=("Segoe UI", 12, "bold"))
        title_label.pack(side="left", padx=10)

        close_btn = tk.Button(
            title_bar, text="✕",
            bg="#e53935", fg="white",
            bd=0, relief="flat",
            font=("Segoe UI", 10, "bold"),
            width=2, height=1,
            command=self.destroy)
        close_btn.pack(side="right", padx=1, pady=2)
        
        min_btn = tk.Button(
            title_bar, text="–",
            bg="#3c3f41", fg="white",
            bd=0, relief="flat",
            font=("Segoe UI", 10, "bold"),
            width=2, height=1,
            command=self._on_minimize)
        min_btn.pack(side="right", padx=1, pady=2)

        #SETTINGS UPPER BUTTONS
        nb = ttk.Notebook(self, style="Bottom.TNotebook")
        nb.pack(fill="both", expand=True)
        
        style.configure("Bottom.TNotebook", tabposition="s")        
        style.layout("TNotebook.Tab", [])

        self.tab_services = ServicesTab(nb, self.svc_repo, on_change=self._refresh_booking_sources)
        self.tab_clients = ClientsTab(nb, self.cli_repo, on_change=self._refresh_booking_sources)
        self.tab_booking = BookingTab(nb, self.cli_repo, self.svc_repo, self.booking_service, on_new_booking=self._on_new_booking)
        self.tab_appointments = AppointmentsTab(nb, self.bk_repo)
        
        nb.add(self.tab_booking)
        nb.add(self.tab_services)
        nb.add(self.tab_clients)
        nb.add(self.tab_appointments)
        
        btn_frame = tk.Frame(self, bg=self["bg"])
        btn_frame.pack(side="bottom", pady=10)

        btn_style = {"font": ("Segoe UI", 12, "bold"), "height": 2, "width": 15}

        btn_booking = tk.Button(btn_frame, text="Запись клиента",
                        command=lambda: switch_tab(self.tab_booking, btn_booking),
                        **btn_style)
        btn_services = tk.Button(btn_frame, text="Услуги автосервиса",
                         command=lambda: switch_tab(self.tab_services, btn_services),
                         **btn_style)
        btn_clients = tk.Button(btn_frame, text="Клиенты",
                        command=lambda: switch_tab(self.tab_clients, btn_clients),
                        **btn_style)
        btn_appointments = tk.Button(btn_frame, text="Записи",
                             command=lambda: switch_tab(self.tab_appointments, btn_appointments),
                             **btn_style)

        btn_booking.pack(side="left", padx=15)
        btn_services.pack(side="left", padx=15)
        btn_clients.pack(side="left", padx=15)
        btn_appointments.pack(side="left", padx=15)

        all_buttons = [btn_booking, btn_services, btn_clients, btn_appointments]
        
        #DESIGN
        self.overrideredirect(True)

        def switch_tab(tab, active_btn):
            nb.select(tab)
            
            for b in all_buttons:
                b.configure(bg="#f0f0f0", fg="black", relief="raised")
            active_btn.configure(bg="#3c3f41", fg="white", relief="sunken")        

        switch_tab(self.tab_booking, btn_booking)

        def start_move(event):
            self._x = event.x
            self._y = event.y

        def do_move(event):
            x = self.winfo_pointerx() - self._x
            y = self.winfo_pointery() - self._y
            self.geometry(f"+{x}+{y}")

        title_bar.bind("<Button-1>", start_move)
        title_bar.bind("<B1-Motion>", do_move)  


    def _on_minimize(self):
      self.update_idletasks()
      self.overrideredirect(False)
      self.iconify()

    def _seed_services_once(self):
        if not self.svc_repo.list_all():
            demo = [
                ("Замена масла", 1500, 60, True),
                ("Диагностика двигателя", 2500, 90, True),
                ("Шиномонтаж (4 колеса)", 2000, 80, True),
                ("Регулировка сход-развала", 3000, 120, True),
                ("Комплексное ТО", 7500, 180, True),
                ("Консультация мастера", 0, 30, True),
            ]
            for name, price, dur, active in demo:
                try:
                    self.svc_repo.add(name, price, dur, active)
                except sqlite3.IntegrityError:
                    pass
                except Exception:
                    pass

    def _refresh_booking_sources(self):
        try:
            self.tab_booking._refresh_sources()
        except Exception:
            pass

    def _on_new_booking(self):
        try:
            self.tab_appointments.refresh()
        except Exception:
            pass
        

if __name__ == "__main__":
    app = AvtoMasterApp()
    app.mainloop()
