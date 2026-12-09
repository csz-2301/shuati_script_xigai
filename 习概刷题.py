# -*- coding: utf-8 -*-
"""
习概刷题 · 单机版（tkinter，无第三方依赖）
- 三种模式：顺序刷 / 随机刷 / 错题重刷
- 答错自动进错题集；错题连续答对 2 次自动移出（像背单词一样反复磨）
- 记录自动存到 刷题记录.json，关掉再开接着刷
快捷键：A/B/C/D 或 1/2/3/4 选答案；Enter / 空格 下一题
"""
import os
import re
import sys
import json
import random
import datetime
import traceback
import tkinter as tk
from tkinter import messagebox

APP_NAME = '习概刷题'
BANK_FILE = '题库.json'
SAVE_FILE = '刷题记录.json'
MASTER_STREAK = 2          # 错题连续答对几次算掌握、自动移出

BG       = '#f2f3f5'
CARD     = '#ffffff'
INK      = '#1b1f24'
MUTED    = '#7c838b'
LINE     = '#e2e5e9'
RED      = '#a3231f'
RED_BG   = '#fdf2f1'
GREEN    = '#1d6b45'
GREEN_BG = '#edf7f1'
BLUE     = '#1f4e79'
PANEL    = '#fafbfc'
UI       = 'Microsoft YaHei UI'


# ------------------------------------------------------------------ 路径
def app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def find_bank():
    for p in (os.path.join(app_dir(), BANK_FILE),
              os.path.join(app_dir(), 'data', BANK_FILE),
              os.path.join(getattr(sys, '_MEIPASS', app_dir()), BANK_FILE),
              os.path.join(os.path.dirname(app_dir()), BANK_FILE)):
        if os.path.isfile(p):
            return p
    return None


def save_path():
    for d in (app_dir(), os.path.expanduser('~')):
        try:
            p = os.path.join(d, SAVE_FILE)
            with open(p, 'a', encoding='utf8'):
                pass
            return p
        except Exception:
            continue
    return os.path.join(os.path.expanduser('~'), SAVE_FILE)


def enable_dpi_awareness():
    """把进程提升到 Per-Monitor V2 DPI 感知。

    不这么做的话，Windows 会把整个窗口当成位图按系统缩放比拉伸，
    在 150%/175% 屏幕上字会糊成一片。返回系统实际 DPI。
    """
    try:
        import ctypes
        u = ctypes.windll.user32
        # 1) Per-Monitor V2（Win10 1703+），最优先
        try:
            if u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return _real_dpi()
        except Exception:
            pass
        # 2) Per-Monitor
        try:
            if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
                return _real_dpi()
        except Exception:
            pass
        # 3) System aware
        try:
            if ctypes.windll.shcore.SetProcessDpiAwareness(1) == 0:
                return _real_dpi()
        except Exception:
            pass
        try:
            u.SetProcessDPIAware()
        except Exception:
            pass
    except Exception:
        pass
    return _real_dpi()


def _real_dpi():
    """取系统 DPI。ctypes 不可用时返回 96，由调用方用 Tk 的值覆盖。"""
    try:
        import ctypes
        u = ctypes.windll.user32
    except Exception:
        return 0
    try:
        u.GetDpiForSystem.restype = ctypes.c_uint
        d = u.GetDpiForSystem()
        if d and 48 <= d <= 600:
            return int(d)
    except Exception:
        pass
    try:
        u.GetDC.restype = ctypes.c_void_p
        u.GetDC.argtypes = [ctypes.c_void_p]
        g = ctypes.windll.gdi32
        g.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
        g.GetDeviceCaps.restype = ctypes.c_int
        hdc = u.GetDC(None)
        if hdc:
            d = g.GetDeviceCaps(ctypes.c_void_p(hdc), 90)
            u.ReleaseDC(None, ctypes.c_void_p(hdc))
            if d and 48 <= d <= 600:
                return int(d)
    except Exception:
        pass
    return 0


# ------------------------------------------------------------------ 存档
class State:
    def __init__(self, path):
        self.path = path
        self.wrong = {}          # "no" -> {"w":错次, "s":连对, "t":时间}
        self.stat = {'a': 0, 'c': 0}
        self.seq = 0             # 顺序模式书签（题库下标）
        self.mode = 'seq'
        self.scale = 1.0
        self.load()

    def load(self):
        try:
            with open(self.path, encoding='utf8') as f:
                d = json.load(f)
            self.wrong = {str(k): dict(v) for k, v in d.get('wrong', {}).items()}
            self.stat = d.get('stat') or {'a': 0, 'c': 0}
            self.seq = int(d.get('seq') or 0)
            self.mode = d.get('mode') or 'seq'
            self.scale = float(d.get('scale') or 1.0)
        except Exception:
            pass

    def save(self):
        try:
            with open(self.path, 'w', encoding='utf8') as f:
                json.dump({'v': 1, 'wrong': self.wrong, 'stat': self.stat,
                           'seq': self.seq, 'mode': self.mode,
                           'scale': self.scale},
                          f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def mark_wrong(self, qno):
        e = self.wrong.setdefault(str(qno), {'w': 0, 's': 0, 't': ''})
        e['w'] = int(e.get('w', 0)) + 1
        e['s'] = 0
        e['t'] = datetime.datetime.now().isoformat(timespec='seconds')

    def mark_right(self, qno):
        """连对达阈值则移出错题集，返回 True"""
        k = str(qno)
        if k not in self.wrong:
            return False
        e = self.wrong[k]
        e['s'] = int(e.get('s', 0)) + 1
        e['t'] = datetime.datetime.now().isoformat(timespec='seconds')
        if e['s'] >= MASTER_STREAK:
            del self.wrong[k]
            return True
        return False

    def streak_of(self, qno):
        e = self.wrong.get(str(qno))
        return int(e.get('s', 0)) if e else None

    def count_wrong(self):
        return len(self.wrong)


# ------------------------------------------------------------------ 主界面
class App:
    def __init__(self, root, bank, state, dpi=0):
        self.root = root
        self.bank = bank
        self.st = state
        self.idx_of_no = {q['no']: i for i, q in enumerate(bank)}

        # 缩放：系统 DPI × 用户手动倍率。字号用磅值，由 tk scaling 驱动，
        # 全是矢量渲染，不经过位图拉伸，所以不会糊。
        try:
            tk_dpi = int(round(root.winfo_fpixels('1i')))
        except Exception:
            tk_dpi = 0
        self.dpi = max(int(dpi or 0), tk_dpi if 48 <= tk_dpi <= 600 else 0, 96)
        self.user_scale = state.scale if 0.7 <= state.scale <= 2.6 else 1.0
        self.S = self.dpi / 96.0 * self.user_scale
        root.tk.call('tk', 'scaling', self.dpi / 72.0 * self.user_scale)

        self.mode = state.mode if state.mode in ('seq', 'rand', 'wrong') else 'seq'
        self.queue = []
        self.pos = 0
        self.cur = None
        self.answered = False

        root.title('%s · 题库 %d 题' % (APP_NAME, len(bank)))
        root.configure(bg=BG)

        self._build()
        self.update_zoom_label()
        self._place_window(1000, 760)
        self.update_stat()
        self.switch_mode(self.mode)
        root.bind('<Key>', self._key)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

    def _place_window(self, w, h):
        P = self.P
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = P(w), P(h)
        w, h = min(w, sw - P(40)), min(h, sh - P(90))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - P(12))
        self.root.minsize(P(840), P(560))
        self.root.geometry('%dx%d+%d+%d' % (w, h, x, y))

    def P(self, v):
        return max(1, int(round(v * self.S)))

    def set_scale(self, factor):
        factor = round(max(0.7, min(2.6, factor)), 3)
        if abs(factor - self.user_scale) < 1e-6:
            return
        self.st.scale = factor
        self.st.save()
        messagebox.showinfo(
            '界面缩放',
            '已设为 %d%%。\n\n关掉程序重新打开后生效。' % int(factor * 100))

    # ---------------- 布局 ----------------
    def _build(self):
        P = self.P
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill='both', expand=True, padx=P(20), pady=(P(14), P(12)))

        top = tk.Frame(outer, bg=BG)
        top.pack(fill='x')
        tk.Label(top, text=APP_NAME, bg=BG, fg=INK,
                 font=(UI, 17, 'bold')).pack(side='left')
        self.stat_lbl = tk.Label(top, text='', bg=BG, fg=MUTED, font=(UI, 10))
        self.stat_lbl.pack(side='right')

        self.zoom_mb = tk.Menubutton(top, text='', bd=0, relief='flat',
                                     cursor='hand2', font=(UI, 9), fg=MUTED, bg=BG,
                                     activebackground=BG, activeforeground=INK,
                                     indicatoron=1)
        self.zoom_mb.pack(side='right', padx=(0, P(14)))
        self.zmenu = tk.Menu(self.zoom_mb, tearoff=0, font=(UI, 10))
        for pct in (100, 110, 125, 140, 150, 175, 200):
            self.zmenu.add_command(
                label='%d%%' % pct,
                command=lambda p=pct: self.set_scale(p / 100.0))
        self.zoom_mb.configure(menu=self.zmenu)

        bar = tk.Frame(outer, bg=BG)
        bar.pack(fill='x', pady=(P(10), P(8)))
        self.mode_btns = {}
        for key, txt in (('seq', '顺序刷'), ('rand', '随机刷'), ('wrong', '错题重刷')):
            b = tk.Button(bar, text=txt, bd=0, relief='flat', cursor='hand2',
                          takefocus=0, font=(UI, 10), padx=P(15), pady=P(6),
                          command=lambda k=key: self.switch_mode(k))
            b.pack(side='left', padx=(0, P(8)))
            self.mode_btns[key] = b
        tk.Button(bar, text='重置记录', bd=0, relief='flat', cursor='hand2',
                  takefocus=0, font=(UI, 9), fg=MUTED, bg=BG,
                  activebackground=BG, command=self.reset).pack(side='right')

        self.pbar = tk.Canvas(outer, height=P(4), bg='#e4e7ea', highlightthickness=0)
        self.pbar.pack(fill='x', pady=(P(2), P(4)))
        self.plbl = tk.Label(outer, text='', bg=BG, fg=MUTED, anchor='w', font=(UI, 9))
        self.plbl.pack(fill='x', pady=(0, P(10)))

        # 底栏先占位，保证永不被正文挤掉
        foot = tk.Frame(outer, bg=BG)
        foot.pack(side='bottom', fill='x', pady=(P(12), 0))
        tk.Label(foot, text='A / B / C / D 或 1 / 2 / 3 / 4 选答案　·　Enter 下一题',
                 bg=BG, fg=MUTED, font=(UI, 9)).pack(side='left')
        self.next_btn = tk.Button(foot, text='下一题  ↵', bd=0, relief='flat',
                                  cursor='hand2', takefocus=0, fg='white', bg=INK,
                                  activebackground='#33383e', activeforeground='white',
                                  font=(UI, 11, 'bold'), padx=P(24), pady=P(7),
                                  command=self.next_q)
        self.next_btn.pack(side='right')
        self.prev_btn = tk.Button(foot, text='上一题', bd=0, relief='flat',
                                  cursor='hand2', takefocus=0, fg=MUTED, bg=BG,
                                  activebackground='#e6e8ea', font=(UI, 10),
                                  padx=P(12), pady=P(7), command=self.prev_q)
        self.prev_btn.pack(side='right', padx=(0, P(10)))

        card = tk.Frame(outer, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill='both', expand=True)
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill='both', expand=True, padx=P(26), pady=P(18))
        self._inner = inner
        inner.bind('<Configure>', self._on_resize)

        self.no_lbl = tk.Label(inner, text='', bg=CARD, fg=RED, anchor='w',
                               font=(UI, 10, 'bold'))
        self.no_lbl.pack(fill='x')

        self.stem = tk.Label(inner, text='', bg=CARD, fg=INK, justify='left',
                             anchor='w', font=(UI, 14), wraplength=P(880))
        self.stem.pack(fill='x', pady=(P(9), P(14)))

        self.opt_box = tk.Frame(inner, bg=CARD)
        self.opt_box.pack(fill='x')
        self.rows = []

        tk.Frame(inner, bg=LINE, height=P(1)).pack(fill='x', pady=(P(16), 0))
        fbwrap = tk.Frame(inner, bg=PANEL)
        fbwrap.pack(fill='both', expand=True)
        self.fb = tk.Text(fbwrap, height=6, bd=0, bg=PANEL, fg=INK, wrap='word',
                          font=(UI, 10), spacing1=2, spacing3=3, padx=P(2),
                          state='disabled', cursor='arrow', highlightthickness=0)
        sb = tk.Scrollbar(fbwrap, command=self.fb.yview, width=P(10), bd=0,
                          relief='flat', bg=PANEL, activebackground='#d8dce0')
        self.fb.configure(yscrollcommand=sb.set)
        self.fb.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.fb.tag_config('ok', foreground=GREEN, font=(UI, 11, 'bold'))
        self.fb.tag_config('no', foreground=RED, font=(UI, 11, 'bold'))
        self.fb.tag_config('hint', foreground=MUTED)
        self.fb.tag_config('dim', foreground='#98a0a7')
        self.fb.tag_config('opt', foreground=INK)
        self.fb.tag_config('note', foreground=BLUE)
        self.fb.tag_config('noteh', foreground=BLUE, font=(UI, 10, 'bold'))

    def _on_resize(self, ev):
        self.stem.configure(wraplength=max(self.P(420), ev.width - self.P(8)))
        self._draw_progress()

    def _key(self, ev):
        k = ev.keysym.lower()
        m = {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'D',
             '1': 'A', '2': 'B', '3': 'C', '4': 'D'}
        if k in m:
            self.choose(m[k])
        elif k in ('return', 'kp_enter', 'space'):
            self.next_q()

    # ---------------- 模式 ----------------
    def switch_mode(self, mode):
        self.mode = mode
        self.st.mode = mode
        self.queue = self.build_queue(mode)
        self.pos = 0
        self._paint_modes()
        if not self.queue:
            self._paint_empty()
            return
        self.show(self.queue[0])

    def build_queue(self, mode):
        n = len(self.bank)
        if mode == 'seq':
            start = min(max(self.st.seq, 0), n - 1)
            return list(range(start, n)) + list(range(0, start))
        if mode == 'rand':
            q = list(range(n))
            random.shuffle(q)
            return q
        items = []
        for k, v in self.st.wrong.items():
            i = self.idx_of_no.get(int(k)) if k.isdigit() else None
            if i is None:
                continue
            items.append((-int(v.get('w', 1)), str(v.get('t', '')), i))
        items.sort()
        return [i[2] for i in items]

    def _paint_modes(self):
        for k, b in self.mode_btns.items():
            on = (k == self.mode)
            b.configure(bg=INK if on else CARD, fg='white' if on else INK,
                        activebackground=INK if on else '#eef0f2',
                        activeforeground='white' if on else INK)
        self.mode_btns['wrong'].configure(text='错题重刷 (%d)' % self.st.count_wrong())

    def _paint_empty(self):
        self.cur = None
        self.no_lbl.configure(text='')
        self.stem.configure(text='错题集是空的 —— 目前没有需要重刷的题。')
        for r in self.rows:
            r['frame'].destroy()
        self.rows = []
        self.plbl.configure(text='')
        self._draw_progress()
        self._set_fb([('ok', '没有待重刷的题。\n'),
                      ('hint', '去「顺序刷」或「随机刷」继续练。答错的题会自动回到这里；'
                               '同一道错题连续答对 %d 次，才会被移出。' % MASTER_STREAK)])

    # ---------------- 渲染 ----------------
    def show(self, idx):
        self.cur = self.bank[idx]
        self.answered = False
        q = self.cur

        self.no_lbl.configure(text='第 %d 题　·　题库 No.%d' % (self.pos + 1, q['no']))
        self.stem.configure(text=self._stem_text(q))

        for r in self.rows:
            r['frame'].destroy()
        self.rows = []
        for o in q['options']:
            self.rows.append(self._make_row(o['k'], o['t']))

        self._set_fb([('hint', '选一个答案，这里会给出逐项解析。')])
        self._draw_progress()

    @staticmethod
    def _stem_text(q):
        t = q.get('stem') or '（题干缺失）'
        # 括号里的填空位用不换行空格，防止“（”和“）”被折行拆到两行
        return re.sub(r'[（(]\s*[）)]', '（\u00a0\u00a0）', t)

    def _make_row(self, key, text):
        P = self.P
        f = tk.Frame(self.opt_box, bg='#fbfbfc', highlightbackground=LINE,
                     highlightthickness=1, cursor='hand2')
        f.pack(fill='x', pady=P(3))
        badge = tk.Label(f, text=key, bg='#eef0f2', fg='#5b6268', width=3,
                         font=(UI, 10, 'bold'), pady=P(7))
        badge.pack(side='left', fill='y')
        lbl = tk.Label(f, text=text, bg='#fbfbfc', fg=INK, justify='left',
                       anchor='w', font=(UI, 11), wraplength=P(820),
                       padx=P(12), pady=P(8))
        lbl.pack(side='left', fill='both', expand=True)
        row = {'frame': f, 'badge': badge, 'lbl': lbl, 'key': key}
        for w in (f, badge, lbl):
            w.bind('<Button-1>', lambda e, k=key: self.choose(k))
            w.bind('<Enter>', lambda e, r=row: self._hover(r, True))
            w.bind('<Leave>', lambda e, r=row: self._hover(r, False))
        return row

    def _hover(self, row, on):
        if self.answered:
            return
        bg = '#eef1f4' if on else '#fbfbfc'
        row['frame'].configure(bg=bg)
        row['lbl'].configure(bg=bg)

    def _set_fb(self, chunks):
        self.fb.configure(state='normal')
        self.fb.delete('1.0', 'end')
        for tag, txt in chunks:
            self.fb.insert('end', txt, tag)
        self.fb.configure(state='disabled')
        self.fb.yview_moveto(0)

    def _draw_progress(self):
        n = len(self.queue)
        self.pbar.delete('all')
        if not n:
            return
        w = self.pbar.winfo_width()
        if w <= 1:
            w = self.P(900)
        frac = (self.pos + 1) / float(n)
        self.pbar.create_rectangle(0, 0, max(3, int(w * frac)), self.P(4),
                                   fill=RED, outline='')

    def update_zoom_label(self):
        if not hasattr(self, 'zoom_mb'):
            return
        pct = int(round(self.user_scale * 100))
        self.zoom_mb.configure(text='缩放 %d%%' % pct)

    def update_stat(self):
        a, c = self.st.stat['a'], self.st.stat['c']
        rate = ('%.0f%%' % (c * 100.0 / a)) if a else '—'
        self.stat_lbl.configure(text='已答 %d　·　正确率 %s　·　错题 %d'
                                     % (a, rate, self.st.count_wrong()))
        self._paint_modes()

    # ---------------- 答题 ----------------
    def choose(self, key):
        if self.answered or not self.cur:
            return
        q = self.cur
        self.answered = True
        correct = (key == q['answer'])

        self.st.stat['a'] += 1
        mastered = False
        if correct:
            self.st.stat['c'] += 1
            mastered = self.st.mark_right(q['no'])
        else:
            self.st.mark_wrong(q['no'])
        self.st.save()

        for r in self.rows:
            k = r['key']
            if k == q['answer']:
                r['frame'].configure(bg=GREEN_BG, highlightbackground='#b6d9c5')
                r['lbl'].configure(bg=GREEN_BG, fg=GREEN, font=(UI, 11, 'bold'))
                r['badge'].configure(bg=GREEN, fg='white')
            elif k == key:
                r['frame'].configure(bg=RED_BG, highlightbackground='#e6bcb9')
                r['lbl'].configure(bg=RED_BG, fg=RED)
                r['badge'].configure(bg=RED, fg='white')
            else:
                r['lbl'].configure(fg='#9aa1a8')

        self._render_fb(correct, mastered)
        self.update_stat()

    def _render_fb(self, correct, mastered):
        q = self.cur
        out = []
        if correct:
            if mastered:
                tail = '　·　连续答对 %d 次，已移出错题集' % MASTER_STREAK
            else:
                s = self.st.streak_of(q['no'])
                tail = ('　·　再连对 %d 次移出错题集' % (MASTER_STREAK - s)) if s else ''
            out.append(('ok', '✔  答对了%s\n' % tail))
        else:
            out.append(('no', '✘  答错了，正确答案是 %s\n' % q['answer']))

        why = q.get('why') or {}
        if why:
            out.append(('hint', '\n'))
            for o in q['options']:
                r = why.get(o['k'])
                if not r:
                    continue
                if o['k'] == q['answer']:
                    out.append(('ok', '%s　' % o['k']))
                else:
                    out.append(('dim', '%s　' % o['k']))
                out.append(('opt', r + '\n'))
        else:
            out.append(('hint', '\n本题暂无逐项解析。\n'))

        note = (q.get('note') or '').strip()
        if note:
            out.append(('hint', '\n'))
            out.append(('noteh', '记忆点　'))
            out.append(('note', note))
        self._set_fb(out)

    # ---------------- 翻页 ----------------
    def next_q(self):
        if not self.cur:
            return
        if not self.answered:
            messagebox.showinfo('还差一步', '先选一个答案。', parent=self.root)
            return

        self.pos += 1
        if self.mode == 'wrong':
            while self.pos < len(self.queue):
                qno = self.bank[self.queue[self.pos]]['no']
                if str(qno) in self.st.wrong:
                    break
                self.pos += 1
            if self.pos >= len(self.queue):
                if self.st.count_wrong() == 0:
                    self._paint_empty()
                    self.update_stat()
                    messagebox.showinfo('通关', '这一轮错题全部拿下，错题集已清空。',
                                        parent=self.root)
                    return
                self.queue = self.build_queue('wrong')
                self.pos = 0
                self.show(self.queue[0])
                return
        else:
            if self.pos >= len(self.queue):
                if self.mode == 'seq':
                    messagebox.showinfo('完成', '题库已过完一遍，从头再来。',
                                        parent=self.root)
                    self.st.seq = 0
                    self.st.save()
                    self.queue = self.build_queue('seq')
                    self.pos = 0
                else:
                    self.queue = self.build_queue('rand')
                    self.pos = 0
            if self.mode == 'seq':
                self.st.seq = self.queue[self.pos]
                self.st.save()

        self.show(self.queue[self.pos])

    def prev_q(self):
        if self.mode == 'wrong' or not self.queue:
            return
        self.pos = (self.pos - 1) % len(self.queue)
        self.show(self.queue[self.pos])
        if self.mode == 'seq':
            self.st.seq = self.queue[self.pos]
            self.st.save()

    # ---------------- 其他 ----------------
    def reset(self):
        if not messagebox.askyesno('重置记录',
                                   '清空错题集和答题统计？\n（题库本身不受影响）',
                                   parent=self.root):
            return
        self.st.wrong = {}
        self.st.stat = {'a': 0, 'c': 0}
        self.st.seq = 0
        self.st.save()
        self.switch_mode('seq')
        self.update_stat()

    def on_close(self):
        self.st.save()
        self.root.destroy()


# ------------------------------------------------------------------ 入口
def main():
    dpi = enable_dpi_awareness()
    path = find_bank()
    if not path:
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror('缺少题库',
                             '没找到 %s。\n请把它和程序放在同一个文件夹里。' % BANK_FILE)
        r.destroy()
        return
    with open(path, encoding='utf8') as f:
        bank = json.load(f)
    bank = [q for q in bank if q.get('answer') in ('A', 'B', 'C', 'D')
            and len(q.get('options') or []) == 4]
    if not bank:
        return

    state = State(save_path())
    root = tk.Tk()
    try:
        App(root, bank, state, dpi)
    except Exception:
        messagebox.showerror('启动失败', traceback.format_exc())
        raise
    root.mainloop()


if __name__ == '__main__':
    main()
