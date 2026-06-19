"""
主界面模块 (tkinter) - v5 Win10 Fluent Design

功能清单：
1. 无边框窗口，Win10 风格标题栏
2. 左右分栏：Win10 设置风格导航
3. 内联展开查看详情，双击打开文件夹
4. 只通过复选框勾选
5. 智能推荐标签
6. Canvas 宽度自适应
7. bind_all 全局滚轮
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess

from app.scanner import Scanner
from app.cleaner import Cleaner
from app.utils import format_size


# ===== Windows 11 现代色彩方案 =====
C = {
    # 层次背景（Win11 米灰色调）
    'bg': '#f3f3f3',           # 窗口底色（柔和浅灰）
    'sidebar': '#fafafa',      # 侧边栏（极浅灰）
    'card': '#ffffff',          # 卡片纯白

    # Win11 强调色（更鲜艳的蓝）
    'accent': '#0067c0',
    'accent_hover': '#0058a3',
    'accent_light': '#e8f4ff',
    'accent_pressed': '#004578',

    # 文字（更深邃的黑色）
    'text': '#1f1f1f',
    'text_secondary': '#5f5f5f',
    'text_hint': '#9e9e9e',

    # 边框 / 分隔（更柔和）
    'border': '#e5e5e5',
    'divider': '#eaeaea',

    # 状态色（Win11 风格）
    'success': '#0f7b0f',
    'success_bg': '#e6f5e6',
    'warning': '#8f6b00',
    'warning_bg': '#fff8e1',
    'danger': '#c42b1c',
    'danger_bg': '#fde7e9',
    'large_bg': '#ffe5e5',

    # 交互
    'hover': '#f0f0f0',
    'detail_selected': '#e8f4ff',
    'detail_normal': '#fafafa',
    'detail_border': '#f0f0f0',

    # 底部栏
    'bottom_bg': '#fafafa',
    'bottom_border': '#e5e5e5',

    # 阴影（Win11 柔和层次）
    'shadow': '#00000018',
}

# 阈值
LARGE_FILE_THRESHOLD = 100 * 1024 * 1024


class ClearApp:
    """Win10 Fluent Design 风格"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title('Clear')
        self._center_window(1020, 700)
        self.root.minsize(940, 600)

        # 无边框 + 1px 边框
        self.root.overrideredirect(True)
        self.root.configure(bg=C['border'])

        # 设置图标（窗口和任务栏）
        self._set_app_icon()

        # 无边框窗口默认不在任务栏显示 → 通过 Win32 API 强制显示
        self._show_in_taskbar()

        # 内部容器（1px 灰色边框）
        self._inner = tk.Frame(self.root, bg=C['bg'])
        self._inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        self._drag_x = 0
        self._drag_y = 0

        # 核心组件
        self.scanner = Scanner()
        self.cleaner = Cleaner()

        # 状态
        self.scan_result = None
        self.scanning = False
        self.cleaning = False
        self.category_vars = {}
        self.result_frames = {}
        self.item_widgets = {}
        self.nav_buttons = {}
        self.nav_indicators = {}
        self.expanded_items = set()

        self.scanner.set_callbacks(
            on_progress=self._on_scan_progress,
            on_complete=self._on_scan_complete,
        )

        self._build_ui()

    def _center_window(self, width, height):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 2
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def _set_app_icon(self):
        """设置窗口和任务栏图标"""
        import sys, os
        try:
            if getattr(sys, 'frozen', False):
                base = sys._MEIPASS
            else:
                base = os.path.dirname(os.path.dirname(__file__))
            ico_path = os.path.join(base, 'Clear.ico')
            if os.path.exists(ico_path):
                self.icon_image = tk.PhotoImage(file=ico_path)
                # 缩略图用于标题栏
                self.icon_small = self.icon_image.subsample(4, 4)
                self.root.iconphoto(True, self.icon_image)
        except Exception:
            pass

    def _show_in_taskbar(self):
        """无边框窗口需要在任务栏显示图标"""
        import ctypes
        from ctypes import wintypes

        # 等窗口创建完成后再操作
        self.root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
        if not hwnd:
            hwnd = self.root.winfo_id()
        hwnd = int(hwnd)

        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        WS_EX_TOOLWINDOW = 0x00000080

        # 获取当前扩展样式
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        # 移除 TOOLWINDOW（如有），添加 APPWINDOW
        style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)

        # SetWindowPos 刷新窗口样式
        SWP_FRAMECHANGED = 0x0020
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOOWNERZORDER = 0x0200
        ctypes.windll.user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER |
            SWP_NOOWNERZORDER | SWP_FRAMECHANGED
        )

        # 设置应用 ID（Win11 任务栏识别用）
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Clear.WindowsCleaner')
        except Exception:
            pass

    # ==================== UI 构建 ====================

    def _build_ui(self):
        inner = self._inner
        self._build_header()
        main = tk.Frame(inner, bg=C['bg'])
        main.pack(fill=tk.BOTH, expand=True)
        self._build_sidebar(main)
        self._build_content(main)
        self._build_bottom()

    def _build_header(self):
        """Win11 风格标题栏：白底 + 柔和分隔"""
        inner = self._inner
        h = tk.Frame(inner, bg=C['card'], height=44,
                     highlightbackground=C['divider'], highlightthickness=1)
        h.pack(fill=tk.X)
        h.pack_propagate(False)

        # 标题栏图标
        if hasattr(self, 'icon_small'):
            icon_label = tk.Label(h, image=self.icon_small, bg=C['card'])
            icon_label.image = self.icon_small  # 保持引用
            icon_label.pack(side=tk.LEFT, padx=(14, 2), pady=8)

        # 标题
        tk.Label(h, text='Clear', font=('Segoe UI', 14, 'bold'),
                fg=C['accent'], bg=C['card']).pack(side=tk.LEFT, pady=10, padx=(4, 0))
        tk.Label(h, text='Windows 清理工具', font=('Segoe UI', 10),
                fg=C['text_secondary'], bg=C['card']).pack(side=tk.LEFT, pady=12)

        # 窗口按钮
        btns = tk.Frame(h, bg=C['card'])
        btns.pack(side=tk.RIGHT)

        def _btn(parent, text, fsize, hover_bg=None, hover_fg=None):
            b = tk.Label(parent, text=text, font=('Segoe UI', fsize),
                        fg=C['text_secondary'], bg=C['card'],
                        cursor='hand2', padx=14)
            b.pack(side=tk.LEFT, fill=tk.Y)
            if hover_bg or hover_fg:
                b.bind('<Enter>', lambda e, bg=hover_bg or C['card'], fg=hover_fg or C['text_secondary']:
                       b.configure(bg=bg, fg=fg))
                b.bind('<Leave>', lambda e: b.configure(bg=C['card'], fg=C['text_secondary']))
            return b

        min_btn = _btn(btns, '—', 13)
        min_btn.bind('<Button-1>', lambda e: self.root.iconify())

        close_btn = _btn(btns, '✕', 11, C['danger'], 'white')
        close_btn.configure(padx=18)
        close_btn.bind('<Button-1>', lambda e: self.root.destroy())

        # 拖动
        def sd(e):
            self._drag_x, self._drag_y = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()
        def dd(e):
            self.root.geometry(f'+{e.x_root - self._drag_x}+{e.y_root - self._drag_y}')

        for w in [h] + [c for c in h.winfo_children() if c not in [btns, min_btn, close_btn]]:
            w.bind('<Button-1>', sd)
            w.bind('<B1-Motion>', dd)

    def _build_sidebar(self, parent):
        """Win11 风格侧边栏 — 柔和底色、微圆角分隔"""
        s = tk.Frame(parent, bg=C['sidebar'], width=260,
                     highlightbackground=C['border'], highlightthickness=1)
        s.pack(side=tk.LEFT, fill=tk.Y)
        s.pack_propagate(False)

        # 顶部间距
        tk.Frame(s, bg=C['sidebar'], height=16).pack()

        # 标题
        tk.Label(s, text='扫描类型', font=('Segoe UI', 13, 'bold'),
                fg=C['text'], bg=C['sidebar']).pack(anchor=tk.W, padx=24, pady=(12, 8))

        # 全选
        self.select_all_var = tk.BooleanVar(value=True)
        self._cb(s, '全选', self.select_all_var, self._toggle_all, padx=24, pady=6)

        # 分隔
        tk.Frame(s, bg=C['divider'], height=2).pack(fill=tk.X, padx=20, pady=12)

        # 导航项
        cats = [
            ('system', '系统垃圾', '🗑'),
            ('software', '软件垃圾', '📦'),
            ('registry', '注册表', '📝'),
            ('shortcut', '快捷方式', '🔗'),
            ('trace', '使用痕迹', '👣'),
        ]

        self.nav_frame = tk.Frame(s, bg=C['sidebar'])
        self.nav_frame.pack(fill=tk.X, padx=10, pady=6)

        for key, name, icon in cats:
            self._add_nav(key, name, icon)

        # 底部占位
        tk.Frame(s, bg=C['sidebar']).pack(fill=tk.BOTH, expand=True)

        # 底部提示
        tk.Frame(s, bg=C['divider'], height=2).pack(fill=tk.X, padx=20, pady=(4, 10))
        self.sidebar_status = tk.Label(s, text='准备扫描', font=('Segoe UI', 9),
                                       fg=C['text_hint'], bg=C['sidebar'])
        self.sidebar_status.pack(anchor=tk.W, padx=24, pady=(2, 20))

    def _add_nav(self, key, name, icon):
        """Win11 风格的导航项：圆角指示器 + hover"""
        frame = tk.Frame(self.nav_frame, bg=C['sidebar'], height=40,
                         highlightthickness=0)
        frame.pack(fill=tk.X, pady=2)
        frame.pack_propagate(False)

        # 左侧选中指示条（圆角细条）
        indicator = tk.Frame(frame, bg=C['sidebar'], width=4)
        indicator.pack(side=tk.LEFT, fill=tk.Y, padx=(4, 0))
        self.nav_indicators[key] = indicator

        # 勾选框
        var = tk.BooleanVar(value=True)
        self.category_vars[key] = var
        cb = tk.Checkbutton(frame, variable=var, bg=C['sidebar'],
                           activebackground=C['sidebar'],
                           selectcolor=C['sidebar'],
                           command=lambda k=key: self._on_cat_toggle(k))
        cb.pack(side=tk.LEFT, padx=(10, 4))

        # 按钮
        btn = tk.Label(frame, text=f'{icon}  {name}', font=('Segoe UI', 11),
                      fg=C['text_secondary'], bg=C['sidebar'],
                      anchor=tk.W, cursor='hand2')
        btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        self.nav_buttons[key] = btn

        # 点击跳转
        def go(k=key):
            self._nav_to(k)
        btn.bind('<Button-1>', lambda e, g=go: g())

        # hover (Win11 风格微圆角)
        def on(e, f=frame, b=btn):
            f.configure(bg='#e8e8e8')
            b.configure(bg='#e8e8e8')
        def off(e, f=frame, b=btn):
            f.configure(bg=C['sidebar'])
            b.configure(bg=C['sidebar'])
        frame.bind('<Enter>', on)
        frame.bind('<Leave>', off)
        btn.bind('<Enter>', on)
        btn.bind('<Leave>', off)

    def _nav_to(self, key):
        """激活导航项并滚动"""
        # 重置所有
        for k, ind in self.nav_indicators.items():
            ind.configure(bg=C['sidebar'])
        for k, btn in self.nav_buttons.items():
            btn.configure(fg=C['text_secondary'], font=('Segoe UI', 11))

        # 激活当前
        self.nav_indicators[key].configure(bg=C['accent'])
        self.nav_buttons[key].configure(fg=C['accent'], font=('Segoe UI', 11, 'bold'))

        # 滚动
        if key in self.result_frames:
            self.canvas.update_idletasks()
            frame = self.result_frames[key]
            y = frame.winfo_y()
            h = self.content_frame.winfo_height()
            if h > 0:
                self.canvas.yview_moveto(y / h)

    def _cb(self, parent, text, var, cmd, **kw):
        """统一风格的 Checkbutton"""
        c = tk.Checkbutton(parent, text=text, variable=var,
                          font=('Segoe UI', 11), bg=C['sidebar'],
                          fg=C['text_secondary'],
                          activebackground=C['sidebar'],
                          selectcolor=C['sidebar'],
                          command=cmd)
        c.pack(anchor=tk.W, **kw)
        return c

    def _build_content(self, parent):
        """右侧内容区 — 左右等距边距"""
        outer = tk.Frame(parent, bg=C['bg'])
        outer.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=28, pady=20)

        # 摘要横幅（Win11 圆角蓝色横条）
        self.summary_frame = tk.Frame(outer, bg=C['accent'], padx=28, pady=20)
        self.summary_frame.pack(fill=tk.X, pady=(0, 20))
        self.summary_frame.pack_forget()

        self.summary_label = tk.Label(self.summary_frame,
                                      text='已发现 0 B 可清理垃圾',
                                      font=('Segoe UI', 16, 'bold'),
                                      fg='white', bg=C['accent'])
        self.summary_label.pack(anchor=tk.W)

        # 滚动区
        cf = tk.Frame(outer, bg=C['bg'])
        cf.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(cf, bg=C['bg'], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(cf, orient=tk.VERTICAL, command=self.canvas.yview)
        self.content_frame = tk.Frame(self.canvas, bg=C['bg'])

        self.content_frame.bind('<Configure>',
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.create_window((0, 0), window=self.content_frame,
                                  anchor=tk.NW, tags='content')
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfig('content', width=e.width))

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.root.bind_all('<MouseWheel>', self._on_wheel)

        self._build_sections()

    def _build_sections(self):
        sections = [
            ('system', '系统垃圾', 'Windows 临时文件、系统日志、内存转储、回收站等'),
            ('software', '软件垃圾', '浏览器缓存、聊天软件缓存、办公软件临时文件等'),
            ('registry', '注册表垃圾', '无效卸载信息、残留启动项、无效文件关联等'),
            ('shortcut', '快捷方式垃圾', '桌面、开始菜单中的无效快捷方式'),
            ('trace', '使用痕迹', '最近文档、运行历史、浏览器历史等'),
        ]
        for key, title, desc in sections:
            self._add_section(key, title, desc)

    def _add_section(self, key, title, desc):
        sec = tk.Frame(self.content_frame, bg=C['bg'])
        sec.pack(fill=tk.X, pady=(0, 16))
        self.result_frames[key] = sec

        # 卡片（Win11 风格：极细边框 + 柔和圆角感）
        card = tk.Frame(sec, bg=C['card'], highlightbackground=C['border'],
                       highlightthickness=1)
        card.pack(fill=tk.X, padx=0)

        # 头部
        hdr = tk.Frame(card, bg=C['card'])
        hdr.pack(fill=tk.X, padx=24, pady=(20, 6))

        tk.Label(hdr, text=title, font=('Segoe UI', 14, 'bold'),
                fg=C['accent'], bg=C['card']).pack(side=tk.LEFT)
        sl = tk.Label(hdr, text='等待扫描', font=('Segoe UI', 10),
                     fg=C['text_hint'], bg=C['card'])
        sl.pack(side=tk.RIGHT)

        tk.Label(card, text=desc, font=('Segoe UI', 9), fg=C['text_secondary'],
                bg=C['card']).pack(anchor=tk.W, padx=24, pady=(0, 8))

        # 结果容器
        lc = tk.Frame(card, bg=C['card'])
        lc.pack(fill=tk.X, padx=24, pady=(6, 18))

        self.item_widgets[key] = {'status': sl, 'container': lc, 'items': {}}

    def _build_bottom(self):
        """底部操作栏（Win11 风格）"""
        inner = self._inner
        bot = tk.Frame(inner, bg=C['bottom_bg'], height=60,
                      highlightbackground=C['bottom_border'], highlightthickness=1)
        bot.pack(fill=tk.X, side=tk.BOTTOM)
        bot.pack_propagate(False)

        self.status_label = tk.Label(bot, text='就绪', font=('Segoe UI', 10),
                                    fg=C['text_secondary'], bg=C['bottom_bg'])
        self.status_label.pack(side=tk.LEFT, padx=24, pady=16)

        self.progress = ttk.Progressbar(bot, mode='indeterminate', length=180)

        # 右侧按钮
        bf = tk.Frame(bot, bg=C['bottom_bg'])
        bf.pack(side=tk.RIGHT, padx=20, pady=10)

        self.scan_btn = self._mk_btn(bf, '开始扫描', C['accent'], self._start_scan)
        self.scan_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.clean_btn = self._mk_btn(bf, '一键清理', C['success'], self._start_clean, tk.DISABLED)
        self.clean_btn.pack(side=tk.LEFT)

    def _mk_btn(self, parent, text, color, cmd, state=tk.NORMAL):
        """Win11 风格按钮（粗体、微圆角视觉）"""
        b = tk.Label(parent, text=f'  {text}  ', font=('Segoe UI', 11, 'bold'),
                    fg='white', bg=color, cursor='hand2',
                    padx=22, pady=8)
        b.bind('<Button-1>', lambda e: cmd())
        if state == tk.DISABLED:
            b.configure(bg=C['border'], fg=C['text_hint'], cursor='arrow')
        else:
            hover = C['accent_hover'] if color == C['accent'] else '#0b6a0b'
            b.bind('<Enter>', lambda e: b.configure(bg=hover))
            b.bind('<Leave>', lambda e: b.configure(bg=color))
        return b

    def _set_btn_state(self, btn, text, color, enabled):
        btn.configure(text=f'  {text}  ')
        if enabled:
            btn.configure(bg=color, fg='white', cursor='hand2')
            hover = C['accent_hover'] if color == C['accent'] else '#0b6a0b'
            btn.bind('<Enter>', lambda e: btn.configure(bg=hover))
            btn.bind('<Leave>', lambda e: btn.configure(bg=color))
        else:
            btn.configure(bg=C['border'], fg=C['text_hint'], cursor='arrow')
            btn.unbind('<Enter>')
            btn.unbind('<Leave>')

    # ==================== 交互 ====================

    def _toggle_all(self):
        v = self.select_all_var.get()
        for var in self.category_vars.values():
            var.set(v)

    def _on_cat_toggle(self, key):
        all_checked = all(v.get() for v in self.category_vars.values())
        self.select_all_var.set(all_checked)

    def _on_wheel(self, event):
        try:
            w = self.root.winfo_containing(event.x_root, event.y_root)
        except:
            return
        if w is None:
            return
        while w is not None:
            if w is self.canvas:
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
                return
            try:
                w = w.master
            except:
                break

    # ==================== 扫描 ====================

    def _start_scan(self):
        if self.scanning:
            return
        selected = [k for k, v in self.category_vars.items() if v.get()]
        if not selected:
            messagebox.showwarning('提示', '请至少选择一个清理类型')
            return

        self.scanning = True
        self._set_btn_state(self.scan_btn, '扫描中...', C['accent'], False)
        self._set_btn_state(self.clean_btn, '一键清理', C['success'], False)
        self.progress.pack(side=tk.LEFT, padx=(12, 0), pady=14)
        self.progress.start()

        self.summary_frame.pack(fill=tk.X, pady=(0, 16), before=self.canvas.master)
        self.summary_label.configure(text='正在扫描...')

        self.expanded_items.clear()
        for key in self.item_widgets:
            c = self.item_widgets[key]['container']
            for w in c.winfo_children():
                w.destroy()
            self.item_widgets[key]['items'] = {}
            self.item_widgets[key]['status'].configure(text='等待扫描...', fg=C['text_hint'])

        km = {'system': '系统垃圾', 'software': '软件垃圾', 'registry': '注册表垃圾',
              'shortcut': '快捷方式垃圾', 'trace': '使用痕迹'}
        self.scanner.scan_categories_async([km[k] for k in selected])

    def _on_scan_progress(self, current, total, name):
        self.root.after(0, lambda: self.status_label.configure(
            text=f'扫描中 ({current}/{total}): {name}'))

    def _on_scan_complete(self, result):
        self.root.after(0, lambda: self._handle_scan_complete(result))

    def _handle_scan_complete(self, result):
        self.scanning = False
        self.scan_result = result
        self.progress.stop()
        self.progress.pack_forget()

        rm = {'system': result.system_junk, 'software': result.software_junk,
              'registry': result.registry_junk, 'shortcut': result.shortcut_junk,
              'trace': result.usage_traces}

        total = 0
        for key, items in rm.items():
            sz = self._render_items(key, items)
            total += sz
            self.item_widgets[key]['status'].configure(
                text=format_size(sz) if sz > 0 else '无垃圾',
                fg=C['warning'] if sz > 0 else C['text_hint'])

        self.summary_label.configure(text=f'已发现 {format_size(total)} 可清理垃圾')
        self.status_label.configure(text='扫描完成')
        self.sidebar_status.configure(text=f'扫描完成 · {format_size(total)}')

        self._set_btn_state(self.scan_btn, '重新扫描', C['accent'], True)
        self._set_btn_state(self.clean_btn, '一键清理', C['success'], True)

    def _render_items(self, key, items):
        container = self.item_widgets[key]['container']
        wdict = self.item_widgets[key]['items']
        active = [it for it in items if it.file_count > 0]

        if not active:
            tk.Label(container, text='  未发现垃圾', font=('Segoe UI', 9),
                    fg=C['text_hint'], bg=C['card']).pack(anchor=tk.W, pady=8)
            return 0

        total = 0
        for item in active:
            sz = item.total_size
            total += sz
            big = sz > LARGE_FILE_THRESHOLD
            ik = f'{key}_{item.name}'

            # 项目行容器（带 hover 分隔）
            row = tk.Frame(container, bg=C['card'], height=38)
            row.pack(fill=tk.X, pady=2)
            row.pack_propagate(False)

            # 推荐等级
            rec = self._item_recommendation(item)
            default_checked = rec != 'not_recommended'
            var = tk.BooleanVar(value=default_checked)
            item.checked = default_checked
            cb = tk.Checkbutton(row, variable=var, bg=C['card'],
                               activebackground=C['card'],
                               selectcolor=C['card'],
                               command=lambda it=item, v=var: setattr(it, 'checked', v.get()))
            cb.pack(side=tk.LEFT, padx=(6, 0))

            nl = tk.Label(row, text=item.name, font=('Segoe UI', 10),
                         fg=C['text'], bg=C['card'], cursor='hand2')
            nl.pack(side=tk.LEFT, padx=(6, 6))

            # 标签
            if rec == 'not_recommended':
                t = tk.Label(row, text=' 不建议 ', font=('Segoe UI', 8),
                            fg=C['danger'], bg=C['danger_bg'], padx=5, pady=1)
            elif rec == 'caution':
                t = tk.Label(row, text=' 谨慎 ', font=('Segoe UI', 8),
                            fg=C['warning'], bg=C['warning_bg'], padx=5, pady=1)
            else:
                t = tk.Label(row, text=' 建议 ', font=('Segoe UI', 8),
                            fg=C['success'], bg=C['success_bg'], padx=5, pady=1)
            t.pack(side=tk.LEFT, padx=(0, 6))

            if big:
                bt = tk.Label(row, text=' 大文件 ', font=('Segoe UI', 8),
                             fg='#c42b1c', bg=C['large_bg'], padx=5, pady=1)
                bt.pack(side=tk.LEFT, padx=(0, 6))

            cl = tk.Label(row, text=f'{item.file_count}项', font=('Segoe UI', 9),
                         fg=C['text_hint'], bg=C['card'])
            cl.pack(side=tk.LEFT, padx=(2, 0))

            sl = tk.Label(row, text=format_size(sz) if sz > 0 else f'{item.file_count} 项',
                         font=('Segoe UI', 10, 'bold'), fg=C['accent'], bg=C['card'])
            sl.pack(side=tk.RIGHT, padx=(6, 2))

            ar = tk.Label(row, text='▶', font=('Segoe UI', 9),
                         fg=C['text_hint'], bg=C['card'], cursor='hand2',
                         width=2)
            ar.pack(side=tk.RIGHT, padx=(0, 4))

            df = tk.Frame(container, bg=C['card'])

            wdict[ik] = {'var': var, 'frame': row, 'item': item,
                         'arrow': ar, 'detail_frame': df, 'expanded': False}

            # 双击打开
            nl.bind('<Double-Button-1>', lambda e, it=item: self._open_loc(it))
            row.bind('<Double-Button-1>', lambda e, it=item: self._open_loc(it))

            # 单击展开
            def toggle(e, ik=ik, it=item):
                self._toggle_detail(ik, it)
            nl.bind('<Button-1>', toggle)
            ar.bind('<Button-1>', toggle)

            # hover
            def h_on(e, r=row, l=nl, c=cl, a=ar, s=sl):
                r.configure(bg=C['hover']); l.configure(bg=C['hover'])
                c.configure(bg=C['hover']); a.configure(bg=C['hover'])
                s.configure(bg=C['hover'])
            def h_off(e, r=row, l=nl, c=cl, a=ar, s=sl):
                r.configure(bg=C['card']); l.configure(bg=C['card'])
                c.configure(bg=C['card']); a.configure(bg=C['card'])
                s.configure(bg=C['card'])
            for w in [row, nl, cl, ar, sl]:
                w.bind('<Enter>', h_on)
                w.bind('<Leave>', h_off)

        return total

    @staticmethod
    def _item_recommendation(item):
        """判断清理推荐等级
        返回: 'suggested' | 'caution' | 'not_recommended'
        """
        full = (item.name + item.sub_category).lower()

        # 不建议清理：涉及用户隐私数据
        no_clean = ['cookie', 'password', 'login', 'session',
                    'autofill', 'autocomplete', 'form data',
                    'saved', 'bookmark', 'favicon',
                    '密码', '登录', '书签',
                    '自动填充', '自动完成', '表单数据',
                    '历史记录', '浏览记录', '下载记录']
        for kw in no_clean:
            if kw in full:
                return 'not_recommended'

        # 谨慎清理：注册表项
        if item.category == '注册表垃圾':
            return 'caution'

        # 浏览历史 - 部分用户可能想保留
        if 'history' in full or '历史' in full:
            return 'not_recommended'

        return 'suggested'

    def _toggle_detail(self, ik, item):
        wdata = None
        for v in self.item_widgets.values():
            if isinstance(v, dict) and 'items' in v and ik in v['items']:
                wdata = v['items'][ik]
                break
        if not wdata:
            return

        if wdata['expanded']:
            wdata['detail_frame'].pack_forget()
            wdata['arrow'].configure(text='▶')
            wdata['expanded'] = False
        else:
            self._build_detail(wdata['detail_frame'], item)
            wdata['detail_frame'].pack(fill=tk.X, padx=0, pady=(0, 8),
                                       after=wdata['frame'])
            wdata['arrow'].configure(text='▼')
            wdata['expanded'] = True

        self.content_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def _build_detail(self, parent, item):
        for w in parent.winfo_children():
            w.destroy()

        # 收集文件
        fws = []
        for f in item.files[:100]:
            try:
                if os.path.isfile(f):
                    fws.append((f, os.path.getsize(f)))
                elif os.path.isdir(f):
                    from app.utils import get_file_size
                    fws.append((f, get_file_size(f)))
            except:
                pass
        fws.sort(key=lambda x: x[1], reverse=True)

        display = fws[:20]
        if not display:
            tk.Label(parent, text='（无具体文件信息）', font=('Segoe UI', 9),
                    fg=C['text_hint'], bg=C['card']).pack(anchor=tk.W, pady=8)
            return

        # 提示行
        tip = tk.Frame(parent, bg=C['card'], padx=0, pady=6)
        tip.pack(fill=tk.X)
        tk.Label(tip, text='单击选中/取消 · 双击打开文件夹', font=('Segoe UI', 8),
                fg=C['text_hint'], bg=C['card']).pack(side=tk.LEFT)
        if len(fws) > 20:
            tk.Label(tip, text=f'共{len(fws)}个, 仅显示前20', font=('Segoe UI', 8),
                    fg=C['text_hint'], bg=C['card']).pack(side=tk.LEFT, padx=12)

        for p, sz in display:
            is_checked = (p not in item.unchecked_files)
            row_bg = C['detail_selected'] if is_checked else C['detail_normal']

            fr = tk.Frame(parent, bg=row_bg,
                         highlightbackground=C['detail_border'], highlightthickness=1,
                         cursor='hand2')
            fr.pack(fill=tk.X, pady=1)

            # 选中指示圆点
            dot_color = C['accent'] if is_checked else C['text_hint']
            dot = tk.Label(fr, text='●', font=('Segoe UI', 8),
                          fg=dot_color, bg=row_bg, padx=8)
            dot.pack(side=tk.LEFT, pady=7)

            dp = p if len(p) < 76 else '...' + p[-73:]
            fl = tk.Label(fr, text=dp, font=('Segoe UI', 9),
                         fg=C['text'] if is_checked else C['text_secondary'],
                         bg=row_bg, anchor=tk.W, cursor='hand2')
            fl.pack(side=tk.LEFT, pady=7, fill=tk.X, expand=True)
            sz_label = tk.Label(fr, text=format_size(sz), font=('Segoe UI', 9),
                              fg=C['warning'] if is_checked else C['text_hint'],
                              bg=row_bg, padx=12)
            sz_label.pack(side=tk.RIGHT, pady=7)

            # === 点击整行 切换选中状态 ===
            def toggle_selection(e, path=p, frm=fr, dt=dot, fn=fl, szl=sz_label, it=item):
                # 切换状态
                if path in it.unchecked_files:
                    it.unchecked_files.discard(path)  # 重新选中
                    new_bg = C['detail_selected']
                    dt.configure(fg=C['accent'], bg=new_bg)
                    fn.configure(fg=C['text'], bg=new_bg)
                    szl.configure(fg=C['warning'], bg=new_bg)
                    frm.configure(bg=new_bg)
                else:
                    it.unchecked_files.add(path)  # 取消选中
                    new_bg = C['detail_normal']
                    dt.configure(fg=C['text_hint'], bg=new_bg)
                    fn.configure(fg=C['text_secondary'], bg=new_bg)
                    szl.configure(fg=C['text_hint'], bg=new_bg)
                    frm.configure(bg=new_bg)

            fr.bind('<Button-1>', toggle_selection)
            dot.bind('<Button-1>', toggle_selection)
            fl.bind('<Button-1>', toggle_selection)
            sz_label.bind('<Button-1>', toggle_selection)

            # === 双击打开文件夹 ===
            def op(p_):
                try:
                    if os.path.isfile(p_):
                        subprocess.Popen(['explorer', '/select,', os.path.normpath(p_)])
                    elif os.path.isdir(p_):
                        subprocess.Popen(['explorer', os.path.normpath(p_)])
                except:
                    pass
            fl.bind('<Double-Button-1>', lambda e, p=p: op(p))
            fr.bind('<Double-Button-1>', lambda e, p=p: op(p))

    def _open_loc(self, item):
        if not item.files:
            return
        t = None
        for f in item.files:
            if os.path.isfile(f):
                t = f; break
            elif os.path.isdir(f) and os.path.exists(f):
                t = f; break
        if t is None:
            d = os.path.dirname(item.files[0])
            if os.path.exists(d):
                t = d
        if t:
            try:
                if os.path.isfile(t):
                    subprocess.Popen(['explorer', '/select,', os.path.normpath(t)])
                else:
                    subprocess.Popen(['explorer', os.path.normpath(t)])
            except:
                pass

    # ==================== 清理 ====================

    def _start_clean(self):
        if self.cleaning or not self.scan_result:
            return
        checked = [it for it in self.scan_result.all_items if getattr(it, 'checked', True)]
        if not checked:
            messagebox.showinfo('提示', '没有勾选任何清理项')
            return

        large = [it for it in checked if it.total_size > LARGE_FILE_THRESHOLD]
        if large:
            names = '\n'.join(f'  • {it.name}: {format_size(it.total_size)}' for it in large[:5])
            if not messagebox.askyesno('确认清理', f'包含以下大文件:\n{names}\n\n确定要清理吗？\n⚠️ 此操作不可恢复'):
                return
        elif not messagebox.askyesno('确认清理', f'将清理 {len(checked)} 项垃圾，确定继续吗？'):
            return

        self.cleaning = True
        self._set_btn_state(self.clean_btn, '清理中...', C['success'], False)
        self._set_btn_state(self.scan_btn, '重新扫描', C['accent'], False)
        self.progress.pack(side=tk.LEFT, padx=(12, 0), pady=14)
        self.progress.start()
        self.status_label.configure(text='正在清理...')

        # 清理前：标记各分类"等待清理"
        cat_map = {'系统垃圾': 'system', '软件垃圾': 'software',
                   '注册表垃圾': 'registry', '快捷方式垃圾': 'shortcut', '使用痕迹': 'trace'}
        for item in checked:
            ck = cat_map.get(item.category)
            if ck and ck in self.item_widgets:
                self.item_widgets[ck]['status'].configure(
                    text='等待清理...', fg=C['warning'])

        self._clean_parallel(checked)

    def _clean_parallel(self, items):
        import threading

        # 类别 → key 映射
        cat_map = {'系统垃圾': 'system', '软件垃圾': 'software',
                   '注册表垃圾': 'registry', '快捷方式垃圾': 'shortcut', '使用痕迹': 'trace'}

        def do():
            total = len(items)
            ok = fail = free = 0

            # 每个分类的已清理计数
            cat_done = {'system': 0, 'software': 0, 'registry': 0, 'shortcut': 0, 'trace': 0}
            cat_total = {'system': 0, 'software': 0, 'registry': 0, 'shortcut': 0, 'trace': 0}
            for it in items:
                ck = cat_map.get(it.category, '')
                if ck in cat_total:
                    cat_total[ck] += 1

            with ThreadPoolExecutor(max_workers=8) as ex:
                fut = {ex.submit(self._del, it): it for it in items}
                for i, f in enumerate(as_completed(fut)):
                    item = fut[f]
                    ck = cat_map.get(item.category, '')
                    try:
                        o, sz = f.result()
                        if o: ok += 1; free += sz
                        else: fail += 1
                    except:
                        fail += 1
                    if ck in cat_done:
                        cat_done[ck] += 1

                    # 更新分类状态
                    def update_status(ck=ck, done=cat_done[ck], tot=cat_total[ck]):
                        if ck in self.item_widgets:
                            self.item_widgets[ck]['status'].configure(
                                text=f'清理中 {done}/{tot}...', fg=C['warning'])

                    self.root.after(0, update_status)

                    # 标记该项 UI 为已清理
                    self.root.after(0, lambda it=item: self._mark_item_cleaned(it))

                    if i % 5 == 0:
                        self.root.after(0, lambda x=i: self.status_label.configure(
                            text=f'清理中 ({x+1}/{total})...'))

            self.root.after(0, lambda: self._clean_done(ok, fail, free, cat_done, cat_total))
        threading.Thread(target=do, daemon=True).start()

    def _del(self, item):
        from app.utils import safe_delete
        if item.category == '注册表垃圾':
            import winreg
            for kp in item.files:
                if kp in item.unchecked_files:
                    continue  # 用户取消勾选此文件
                try:
                    up = kp.upper()
                    if up.startswith('HKCU\\'):
                        h, sp = winreg.HKEY_CURRENT_USER, kp[5:]
                    elif up.startswith('HKLM\\'):
                        h, sp = winreg.HKEY_LOCAL_MACHINE, kp[5:]
                    else:
                        continue
                    k = winreg.OpenKey(h, sp)
                    winreg.DeleteKey(h, sp)
                    winreg.CloseKey(k)
                except:
                    pass
            return True, 0
        freed = 0
        for fp in item.files:
            if fp in item.unchecked_files:
                continue  # 用户取消勾选此文件
            try:
                if os.path.isfile(fp):
                    sz = os.path.getsize(fp)
                    o, _ = safe_delete(fp)
                    if o: freed += sz
                elif os.path.isdir(fp):
                    from app.utils import get_file_size
                    sz = get_file_size(fp)
                    o, _ = safe_delete(fp)
                    if o: freed += sz
            except:
                pass
        return True, freed

    def _mark_item_cleaned(self, item):
        """将某个 item 的行标记为已清理"""
        for key, wdict in self.item_widgets.items():
            if not isinstance(wdict, dict) or 'items' not in wdict:
                continue
            for ik, wdata in wdict['items'].items():
                if wdata['item'] is item:
                    row = wdata['frame']
                    row.configure(bg=C['success_bg'])
                    for child in row.winfo_children():
                        if isinstance(child, tk.Label) and child is not wdata.get('arrow'):
                            try:
                                child.configure(bg=C['success_bg'])
                            except:
                                pass
                    # 追加已清理标记
                    done_lbl = tk.Label(row, text=' ✓', font=('Segoe UI', 11, 'bold'),
                                       fg=C['success'], bg=C['success_bg'])
                    done_lbl.pack(side=tk.RIGHT, padx=4, pady=2)
                    wdata['done_label'] = done_lbl
                    return

    def _clean_done(self, ok, fail, free, cat_done, cat_total):
        self.cleaning = False
        self.progress.stop()
        self.progress.pack_forget()

        # 更新各分类状态为"已清理"
        cat_names = {'system': '系统垃圾', 'software': '软件垃圾',
                     'registry': '注册表垃圾', 'shortcut': '快捷方式垃圾', 'trace': '使用痕迹'}
        for ck in cat_done:
            if ck in self.item_widgets:
                d, t = cat_done.get(ck, 0), cat_total.get(ck, 0)
                if t > 0:
                    self.item_widgets[ck]['status'].configure(
                        text=f'已清理 {d}/{t} 项', fg=C['success'])
                else:
                    self.item_widgets[ck]['status'].configure(
                        text='无待清理项', fg=C['text_hint'])

        self.summary_label.configure(text=f'清理完成！释放 {format_size(free)}')
        self.status_label.configure(text=f'✅ 成功 {ok} · ❌ 失败 {fail}')
        self.sidebar_status.configure(text=f'已释放 {format_size(free)}')

        self._set_btn_state(self.clean_btn, '清理完成', C['success'], False)
        self._set_btn_state(self.scan_btn, '重新扫描', C['accent'], True)

        # 不再弹窗 —— 结果直接显示在界面上

    def run(self):
        self.root.mainloop()
