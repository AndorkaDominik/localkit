"""Shared presentation layer for the Toolbox desktop application."""

import tkinter as tk
from tkinter import ttk

try:
    import ttkbootstrap
except ImportError:
    ttkbootstrap = None

BG = "#10151f"
SURFACE = "#171e2b"
SIDEBAR = "#0c111a"
INPUT = "#111824"
BORDER = "#293448"
TEXT = "#e9edf5"
MUTED = "#8e9bb0"
ACCENT = "#52d6bd"


def configure_theme(root):
    # Keep the existing TkinterDnD root and its native drop registrations.
    style = ttkbootstrap.Style(theme="catppuccin-dark") if ttkbootstrap else ttk.Style(root)
    if not ttkbootstrap:
        style.theme_use("clam")
    root.configure(bg=BG)
    root.option_add("*Font", "{Segoe UI} 10")
    root.option_add("*TCombobox*Listbox.background", INPUT)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", "#254d49")
    style.configure(".", font=("Segoe UI", 10), background=SURFACE, foreground=TEXT)
    style.configure("TFrame", background=SURFACE)
    style.configure("Workspace.TFrame", background=BG)
    style.configure("TLabel", background=SURFACE, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"))
    style.configure(
        "TButton",
        padding=(14, 9),
        background="#253044",
        foreground=TEXT,
        borderwidth=0,
        bordercolor="#253044",
        focusthickness=0,
    )
    style.map(
        "TButton",
        background=[("disabled", "#202838"), ("pressed", "#35445c"), ("active", "#303e55")],
        foreground=[("disabled", "#66748a")],
    )
    style.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#0b2824",
        bordercolor=ACCENT,
        font=("Segoe UI", 10, "bold"),
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", "#25443f"), ("pressed", "#36b69e"), ("active", "#78e3ce")],
        foreground=[("disabled", MUTED), ("!disabled", "#0b2824")],
    )
    for widget in ("TEntry", "TCombobox"):
        style.configure(
            widget,
            fieldbackground=INPUT,
            background=INPUT,
            foreground=TEXT,
            insertcolor=TEXT,
            arrowcolor=MUTED,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=8,
        )
        style.map(
            widget,
            fieldbackground=[("readonly", INPUT)],
            foreground=[("disabled", MUTED), ("readonly", TEXT)],
            bordercolor=[("focus", ACCENT)],
        )
    style.configure("TCheckbutton", background=SURFACE, foreground=TEXT, padding=(0, 5))
    style.map("TCheckbutton", background=[("active", SURFACE)])
    style.configure(
        "Horizontal.TProgressbar",
        background=ACCENT,
        troughcolor=INPUT,
        bordercolor=INPUT,
        thickness=6,
    )
    style.configure(
        "Treeview",
        background=SURFACE,
        fieldbackground=SURFACE,
        foreground=TEXT,
        rowheight=36,
        borderwidth=0,
        font=("Segoe UI", 10),
    )
    style.configure(
        "Treeview.Heading",
        background="#202a3b",
        foreground=MUTED,
        padding=(10, 12),
        font=("Segoe UI", 10, "bold"),
        relief="flat",
    )
    style.map("Treeview", background=[("selected", "#254d49")], foreground=[("selected", TEXT)])
    return style


def card(parent, padding=18):
    return ttk.Frame(parent, padding=padding)


def section(parent, title, description=None):
    ttk.Label(parent, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 8))
    if description:
        ttk.Label(
            parent, text=description, style="Muted.TLabel", wraplength=230, justify="left"
        ).pack(anchor="w", pady=(0, 14))


def drop_area(parent, text, command):
    label = tk.Label(
        parent,
        text="+   " + text,
        bg="#192b30",
        fg=ACCENT,
        font=("Segoe UI", 11, "bold"),
        height=4,
        cursor="hand2",
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground="#2b514f",
    )
    label.bind("<Button-1>", lambda _: command())
    label.bind("<Enter>", lambda _: label.configure(bg="#203a3c"))
    label.bind("<Leave>", lambda _: label.configure(bg="#192b30"))
    return label


def empty_state(canvas, title, description):
    label = tk.Label(
        canvas,
        text=title + "\n\n" + description,
        bg=SURFACE,
        fg=MUTED,
        font=("Segoe UI", 11),
        justify="center",
        wraplength=360,
    )
    label.place(relx=0.5, rely=0.46, anchor="center")
    canvas.empty_label = label
    return label


class ToolboxShell:
    """Sidebar navigation around the existing tool frames and callbacks."""

    def __init__(self, root, output_var, choose_output, choose_ffmpeg):
        self.root = root
        self.pages = []
        self.buttons = []
        self.current = None
        root.title("The Toolbox")
        root.geometry("1320x860")
        root.minsize(1120, 740)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)
        self.sidebar = tk.Frame(root, bg=SIDEBAR, width=220)
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        brand = tk.Frame(self.sidebar, bg=SIDEBAR)
        brand.pack(fill="x", padx=22, pady=(28, 30))
        tk.Label(
            brand, text="T", font=("Segoe UI", 18, "bold"), bg=ACCENT, fg=SIDEBAR, width=2
        ).pack(side="left", padx=(0, 10))
        tk.Label(
            brand, text="THE TOOLBOX", bg=SIDEBAR, fg=TEXT, font=("Segoe UI", 12, "bold")
        ).pack(side="left")
        footer = tk.Frame(self.sidebar, bg=SIDEBAR)
        footer.pack(side="bottom", fill="x", padx=20, pady=22)
        tk.Frame(footer, bg=BORDER, height=1).pack(fill="x", pady=(0, 16))
        tk.Label(
            footer,
            text="ONE PLACE. EVERY TOOL.",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w")
        tk.Label(
            footer,
            text="Compress. Organize. Download.",
            bg=SIDEBAR,
            fg="#61718b",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(6, 0))
        main = tk.Frame(root, bg=BG)
        main.grid(row=0, column=1, sticky="nsew")
        toolbar = tk.Frame(main, bg=BG)
        toolbar.pack(fill="x", padx=28, pady=(20, 0))
        tk.Label(toolbar, text="WORKSPACE  /", bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(
            side="left"
        )
        self.breadcrumb = tk.Label(toolbar, bg=BG, fg=ACCENT, font=("Segoe UI", 9))
        self.breadcrumb.pack(side="left", padx=8)
        ttk.Button(toolbar, text="FFmpeg setup", command=choose_ffmpeg).pack(side="right")
        heading = tk.Frame(main, bg=BG)
        heading.pack(fill="x", padx=28, pady=(24, 20))
        self.title = tk.Label(heading, bg=BG, fg=TEXT, font=("Segoe UI", 25, "bold"))
        self.title.pack(anchor="w")
        self.subtitle = tk.Label(
            heading, bg=BG, fg=MUTED, font=("Segoe UI", 10), justify="left", anchor="w"
        )
        self.subtitle.pack(anchor="w", pady=(7, 0), fill="x")
        self.host = tk.Frame(main, bg=BG)
        self.host.pack(fill="both", expand=True, padx=28, pady=(0, 18))
        self.host.rowconfigure(0, weight=1)
        self.host.columnconfigure(0, weight=1)
        self.host.grid_propagate(False)
        destination = tk.Frame(main, bg=BG)
        destination.pack(fill="x", padx=28, pady=(0, 18))
        ttk.Button(destination, text="Change folder", command=choose_output).pack(
            side="right", padx=(14, 0)
        )
        tk.Label(
            destination, text="OUTPUT FOLDER", bg=BG, fg=MUTED, font=("Segoe UI", 8, "bold")
        ).pack(anchor="w")
        self.output_label = tk.Label(
            destination, textvariable=output_var, bg=BG, fg=TEXT, anchor="w", font=("Segoe UI", 9)
        )
        self.output_label.pack(fill="x", pady=(4, 0))
        status_bar = tk.Frame(root, bg=SIDEBAR)
        status_bar.grid(row=1, column=1, sticky="ew")
        tk.Label(status_bar, text="●", bg=SIDEBAR, fg=ACCENT).pack(
            side="left", padx=(24, 8), pady=8
        )
        self.status = tk.Label(
            status_bar, text="Ready", bg=SIDEBAR, fg=MUTED, anchor="w", font=("Segoe UI", 9)
        )
        self.status.pack(side="left", fill="x", expand=True)
        tk.Label(
            status_bar, text="THE TOOLBOX", bg=SIDEBAR, fg="#61718b", font=("Segoe UI", 8)
        ).pack(side="right", padx=24)

    def group(self, title):
        tk.Label(
            self.sidebar,
            text=title.upper(),
            bg=SIDEBAR,
            fg="#61718b",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(fill="x", padx=24, pady=(16, 8))

    def add(self, page, text, description, symbol):
        index = len(self.pages)
        page.grid(row=0, column=0, sticky="nsew")
        page.grid_remove()
        self.pages.append((page, text, description))
        button = tk.Button(
            self.sidebar,
            text=f"{symbol}    {text}",
            anchor="w",
            bg=SIDEBAR,
            fg=MUTED,
            activebackground="#1c2938",
            activeforeground=TEXT,
            bd=0,
            relief="flat",
            cursor="hand2",
            font=("Segoe UI", 10),
            padx=14,
            pady=10,
            command=lambda: self.select(index),
        )
        button.pack(fill="x", padx=12, pady=2)
        button.bind("<Enter>", lambda _: button.configure(bg="#1c2938"))
        button.bind(
            "<Leave>",
            lambda _: button.configure(bg="#1b3536" if self.current == index else SIDEBAR),
        )
        self.buttons.append(button)
        if self.current is None:
            self.select(0)

    def select(self, index):
        if self.current is not None:
            self.pages[self.current][0].grid_remove()
            self.buttons[self.current].configure(bg=SIDEBAR, fg=MUTED)
        self.current = index
        page, title, description = self.pages[index]
        page.grid()
        self.buttons[index].configure(bg="#1b3536", fg=ACCENT)
        self.title.configure(text=title)
        self.subtitle.configure(text=description)
        self.breadcrumb.configure(text=title)


def guide_panel(parent, title, steps, note):
    """A short, stable guide beside form-based tools."""
    panel = card(parent)
    panel.configure(width=250)
    panel.pack(side="right", fill="y", padx=(14, 0))
    panel.pack_propagate(False)
    section(panel, title)
    for index, (heading, detail) in enumerate(steps, 1):
        ttk.Label(
            panel, text=f"0{index}   {heading}", foreground=ACCENT, font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(16, 8))
        ttk.Label(panel, text=detail, wraplength=208, justify="left", style="Muted.TLabel").pack(
            anchor="w"
        )
    ttk.Separator(panel).pack(fill="x", pady=24)
    ttk.Label(panel, text=note, style="Muted.TLabel", wraplength=208, justify="left").pack(
        anchor="w"
    )
    return panel
