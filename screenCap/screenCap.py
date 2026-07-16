import os
import threading
from tkinter import simpledialog, messagebox, filedialog
import pyautogui
import cv2
import numpy as np
from datetime import datetime
import tkinter as tk
import time
from PIL import Image, ImageTk
import subprocess

# --- RegionSelector and select_region for draggable region selection ---
class RegionSelector(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.attributes('-fullscreen', True)
        self.attributes('-alpha', 0.3)
        self.config(bg='black')
        self.start_x = self.start_y = self.end_x = self.end_y = None
        self.rect = None
        self.canvas = tk.Canvas(self, cursor="cross", bg="black")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.selected_region = None

    def on_press(self, event):
        self.start_x = self.canvas.canvasx(event.x)
        self.start_y = self.canvas.canvasy(event.y)
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline='red', width=2)

    def on_drag(self, event):
        cur_x = self.canvas.canvasx(event.x)
        cur_y = self.canvas.canvasy(event.y)
        self.canvas.coords(self.rect, self.start_x, self.start_y, cur_x, cur_y)

    def on_release(self, event):
        self.end_x = self.canvas.canvasx(event.x)
        self.end_y = self.canvas.canvasy(event.y)
        x1, y1 = int(self.start_x), int(self.start_y)
        x2, y2 = int(self.end_x), int(self.end_y)
        x, y = min(x1, x2), min(y1, y2)
        w, h = abs(x2 - x1), abs(y2 - y1)
        self.selected_region = (x, y, w, h)
        self.destroy()

def select_region(root):
    selector = RegionSelector(root)
    root.wait_window(selector)
    return selector.selected_region

# --- Name Dialog (Bottom-right) ---
class NameDialog(tk.Toplevel):
    def __init__(self, parent, title="Enter Name", prompt="Enter filename:"):
        super().__init__(parent)
        self.title(title)
        self.result = None
        self.configure(bg="#23272f")
        self.resizable(False, False)

        label = tk.Label(self, text=prompt, font=("Segoe UI", 10), fg="#ffffff", bg="#23272f")
        label.pack(padx=12, pady=(10, 4), anchor="w")

        self.entry = tk.Entry(self, font=("Segoe UI", 11), bg="#2f3136", fg="#ffffff", insertbackground="#ffffff")
        self.entry.pack(padx=12, pady=(0, 8), fill=tk.X)
        self.entry.focus_force()

        btn_frame = tk.Frame(self, bg="#23272f")
        btn_frame.pack(padx=12, pady=(0, 10), anchor="e")

        ok_btn = tk.Button(btn_frame, text="OK", command=self.ok_click, bg="#43b581", fg="#ffffff", width=8)
        ok_btn.pack(side=tk.LEFT, padx=(0, 5))
        cancel_btn = tk.Button(btn_frame, text="Cancel", command=self.cancel_click, bg="#f04747", fg="#ffffff", width=8)
        cancel_btn.pack(side=tk.LEFT)

        self.bind('<Return>', lambda e: self.ok_click())
        self.bind('<Escape>', lambda e: self.cancel_click())

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()
        # Place with smaller corner margin so it sits near bottom-right
        x = max(0, sw - w - 8)
        y = max(0, sh - h - 8)
        self.geometry(f'+{x}+{y}')
        self.attributes('-topmost', True)

    def ok_click(self):
        self.result = self.entry.get().strip()
        self.destroy()

    def cancel_click(self):
        self.result = None
        self.destroy()

# --- Main Application ---
class ScreenCapApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Screen Capture App")
        self.root.configure(bg="#23272f")
        self.folder_name = "MyScreenCaptures"
        self.recording = False
        self.record_thread = None
        self.start_time = None

        # Checkmark overlay state
        self.checkmark_overlays = []

        # Pause/resume state
        self.paused = False
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.total_paused_time = 0
        self.pause_start_time = None

        # Modern font
        font_title = ("Segoe UI", 18, "bold")
        font_desc = ("Segoe UI", 11)
        font_label = ("Segoe UI", 10)
        font_button = ("Segoe UI", 11, "bold")

        # Title
        tk.Label(
            root,
            text="Screen Capture App",
            font=font_title,
            fg="#ffffff",
            bg="#23272f",
            pady=10
        ).pack()

        # Description
        desc = (
            "Take screenshots and record your screen easily.\n"
            "Press the 's' key at any time (while this window is focused) to instantly take a full-screen screenshot and place a red checkmark where the mouse is."
        )
        tk.Label(
            root,
            text=desc,
            font=font_desc,
            fg="#b0b3b8",
            bg="#23272f",
            wraplength=400,
            justify="center",
            pady=5
        ).pack()

        # Save folder label
        self.folder_label = tk.Label(
            root,
            text=f"Save Folder: {self.folder_name}",
            font=font_label,
            fg="#b0b3b8",
            bg="#23272f"
        )
        self.folder_label.pack(pady=(10, 0))

        # Set Save Folder button
        tk.Button(
            root,
            text="Set Save Folder",
            command=self.set_save_folder,
            font=font_button,
            bg="#5865f2",
            fg="#ffffff",
            activebackground="#4752c4",
            activeforeground="#ffffff",
            bd=0,
            padx=10,
            pady=5
        ).pack(pady=(5, 15))

        # Timer label
        self.timer_label = tk.Label(
            root,
            text="Recording Time: 00:00:00",
            font=("Segoe UI", 12, "bold"),
            fg="#43b581",
            bg="#23272f"
        )
        self.timer_label.pack(pady=(0, 10))

        # Button frame for better layout
        btn_frame = tk.Frame(root, bg="#23272f")
        btn_frame.pack(pady=5)

        def modern_btn(text, cmd):
            return tk.Button(
                btn_frame,
                text=text,
                command=cmd,
                font=font_button,
                bg="#36393f",
                fg="#ffffff",
                activebackground="#5865f2",
                activeforeground="#ffffff",
                bd=0,
                padx=16,
                pady=8,
                width=18
            )

        modern_btn("Take Screenshot", self.take_screenshot_gui).pack(pady=4)
        modern_btn("Place Checkmark", self.place_checkmark_gui).pack(pady=4)
        modern_btn("Remove Checkmark", self.remove_checkmark_gui).pack(pady=4)
        modern_btn("Start Recording", self.start_recording_gui).pack(pady=4)
        modern_btn("Pause Recording", self.pause_recording_gui).pack(pady=4)
        modern_btn("Resume Recording", self.resume_recording_gui).pack(pady=4)
        modern_btn("Stop Recording", self.stop_recording_gui).pack(pady=4)
        modern_btn("View Clipboard", self.open_clipboard).pack(pady=4)
        modern_btn("Exit", self.on_exit).pack(pady=4)

        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)  # Handle window close

        # Bind 's' key to take a full-screen screenshot
        self.root.bind('<s>', self.take_fullscreen_screenshot_event)
        # Bind 'a' key to take a named screenshot
        self.root.bind('<a>', self.take_named_screenshot_event)
        # Bind 'x' key to place a red checkmark at the current mouse position
        self.root.bind('<x>', self.place_checkmark_event)
        # Bind Delete key to remove the checkmark overlay
        self.root.bind('<Delete>', self.remove_checkmark_event)
        # Bind 'r' key to start recording
        self.root.bind('<r>', self.start_recording_event)
        # Bind 'p' key to pause recording
        self.root.bind('<p>', self.pause_recording_event)
        # Bind 'c' key to resume recording
        self.root.bind('<c>', self.resume_recording_event)

        # Bind 'e' key to stop and save recording
        self.root.bind('<e>', self.stop_recording_event)
        # Bind 'Escape' key to remove ALL checkmarks
        self.root.bind('<Escape>', self.remove_all_checkmarks_event)

        # Bind '

        # Bind focus events to manage checkmark visibility
        self.root.bind('<FocusIn>', self.on_window_focus_in)
        self.root.bind('<FocusOut>', self.on_window_focus_out)

        # Try to register global hotkeys (if `keyboard` module is available)
        self.setup_global_hotkeys()


    def set_save_folder(self):
        folder = filedialog.askdirectory(title="Select Folder to Save Captures")
        if folder:
            self.folder_name = folder
            self.folder_label.config(text=f"Save Folder: {self.folder_name}")
            messagebox.showinfo("Folder Set", f"Save folder set to:\n{folder}")

    def on_window_focus_in(self, event=None):
        """Show all checkmark overlays when main window gains focus"""
        for overlay in self.checkmark_overlays:
            overlay.deiconify()

    def on_window_focus_out(self, event=None):
        """Hide all checkmark overlays when main window loses focus"""
        for overlay in self.checkmark_overlays:
            overlay.withdraw()

    def on_exit(self):
        if self.recording:
            self.recording = False
            self.pause_event.set()
            if self.record_thread is not None:
                self.record_thread.join()
        self.root.destroy()

    def open_clipboard(self):
        ClipboardDashboard(self.root, self.folder_name)

    def take_screenshot_gui(self):
        filename = simpledialog.askstring("Filename", "Enter screenshot filename (leave blank for default):")
        use_region = messagebox.askyesno("Region", "Select a region? (Yes = drag to select, No = full screen)")
        region = None
        self.root.withdraw()  # Always hide main window before screenshot
        try:
            if use_region:
                region = select_region(self.root)
                if not region or region[2] == 0 or region[3] == 0:
                    self.root.deiconify()
                    messagebox.showerror("Error", "No region selected.")
                    return
            self.take_screenshot(self.folder_name, filename if filename else None, region)
        finally:
            self.root.deiconify()  # Always show main window again
        messagebox.showinfo("Done", "Screenshot taken.")

    def place_checkmark_event(self, event=None):
        self.place_checkmark_gui()

    def place_checkmark_gui(self):
        self.create_checkmark_overlay()

    def remove_checkmark_event(self, event=None):
        self.remove_checkmark_gui()

    def remove_checkmark_gui(self):
        if self.checkmark_overlays:
            overlay = self.checkmark_overlays.pop()
            overlay.destroy()
            self.show_temp_notification("Most recent checkmark removed", duration=1200)
        else:
            self.show_temp_notification("No checkmark to remove", duration=1200)

    def remove_all_checkmarks_event(self, event=None):
        self.remove_all_checkmarks_gui()

    def remove_all_checkmarks_gui(self):
        if self.checkmark_overlays:
            while self.checkmark_overlays:
                overlay = self.checkmark_overlays.pop()
                try:
                    overlay.destroy()
                except Exception:
                    pass
            self.show_temp_notification("All checkmarks removed", duration=1200)
        else:
            self.show_temp_notification("No checkmarks to remove", duration=1200)

    def create_checkmark_overlay(self):
        mouse_x, mouse_y = pyautogui.position()
        overlay_size = 16
        # Position overlay so the checkmark is centered at the mouse location
        pos_x = max(0, mouse_x - overlay_size // 2)
        pos_y = max(0, mouse_y - overlay_size // 2)
        overlay = tk.Toplevel(self.root)
        overlay.overrideredirect(True)
        overlay.attributes('-topmost', True)
        overlay.geometry(f"{overlay_size}x{overlay_size}+{pos_x}+{pos_y}")
        overlay.config(bg='magenta')
        try:
            overlay.attributes('-transparentcolor', 'magenta')
        except Exception:
            pass

        canvas = tk.Canvas(overlay, width=overlay_size, height=overlay_size, bg='magenta', highlightthickness=0)
        canvas.pack(fill='both', expand=True)
        line_opts = {'fill': 'red', 'width': 3, 'capstyle': tk.ROUND}
        canvas.create_line(overlay_size * 0.2, overlay_size * 0.55, overlay_size * 0.45, overlay_size * 0.8, **line_opts)
        canvas.create_line(overlay_size * 0.45, overlay_size * 0.8, overlay_size * 0.82, overlay_size * 0.22, **line_opts)

        overlay.bind('<Button-1>', lambda e, o=overlay: self.remove_specific_checkmark(o))
        self.checkmark_overlays.append(overlay)
        self.show_temp_notification("Checkmark placed", duration=1200)

    def remove_specific_checkmark(self, overlay):
        try:
            self.checkmark_overlays.remove(overlay)
        except ValueError:
            pass
        overlay.destroy()
        self.show_temp_notification("Checkmark removed", duration=1200)

    def take_named_screenshot_event(self, event=None):
        dialog = NameDialog(self.root, title="Screenshot Name", prompt="Enter screenshot filename (leave blank for default):")
        self.root.wait_window(dialog)
        filename = dialog.result
        if filename is None:
            return

        # Always take full-screen screenshot for 'a' key
        self.root.withdraw()
        try:
            self.take_screenshot(self.folder_name, filename if filename else None, region=None)
        finally:
            self.root.deiconify()

        self.show_temp_notification("Full-screen screenshot taken (named file).", duration=1000)

    def start_recording_event(self, event=None):
        if self.recording:
            messagebox.showwarning("Warning", "Already recording!")
            return
        self.start_recording_gui()

    def stop_recording_event(self, event=None):
        # Stop recording and save if currently recording
        self.stop_recording_gui()

    def show_temp_notification(self, message, duration=1000):
        notif = tk.Toplevel(self.root)
        notif.overrideredirect(True)
        notif.attributes('-topmost', True)
        notif.configure(bg='black')
        # Center the notification near the main window
        x = self.root.winfo_x() + 100
        y = self.root.winfo_y() + 100
        notif.geometry(f"+{x}+{y}")
        label = tk.Label(notif, text=message, bg='black', fg='white', font=("Segoe UI", 12))
        label.pack(ipadx=20, ipady=10)
        notif.after(duration, notif.destroy)

    def take_fullscreen_screenshot_event(self, event=None):
        self.root.withdraw()
        try:
            self.take_screenshot(self.folder_name)
        finally:
            self.root.deiconify()
        # Place a red checkmark at the current mouse position after taking the screenshot
        try:
            self.create_checkmark_overlay()
        except Exception:
            pass
        self.show_temp_notification("Screenshot taken and checkmark placed (via 's' key).", duration=1000)

    def _global_s_action(self):
        """Action run on the Tk main thread when global 's' hotkey is pressed."""
        # Hide main window briefly to avoid it appearing in the screenshot
        try:
            self.root.withdraw()
            try:
                self.take_screenshot(self.folder_name)
            finally:
                self.root.deiconify()
            try:
                self.create_checkmark_overlay()
            except Exception:
                pass
            self.show_temp_notification("Screenshot taken and checkmark placed (global 's').", duration=1000)
        except Exception:
            pass

    def setup_global_hotkeys(self):
        """Register global hotkeys using the `keyboard` module if available.

        Registers:
        - 's' -> full-screen screenshot + checkmark
        - 'x' -> place checkmark
        - 'delete' -> remove most recent checkmark
        """
        try:
            import keyboard
        except Exception:
            # keyboard module not available; do nothing (optional notification)
            try:
                self.show_temp_notification("Global hotkeys unavailable (install 'keyboard' module).", 2500)
            except Exception:
                pass
            return

        try:
            # Register callbacks that schedule work on the Tk main thread
            keyboard.on_press_key('s', lambda e: self.root.after(0, self._global_s_action))
            keyboard.on_press_key('x', lambda e: self.root.after(0, self.place_checkmark_event))
            keyboard.on_press_key('delete', lambda e: self.root.after(0, self.remove_checkmark_event))
            # Global hotkeys for stop recording and remove all checkmarks
            keyboard.on_press_key('e', lambda e: self.root.after(0, self.stop_recording_event))
            keyboard.on_press_key('esc', lambda e: self.root.after(0, self.remove_all_checkmarks_event))
        except Exception:
            # Silently ignore registration errors
            pass

    def pause_recording_event(self, event=None):
        if self.recording and not self.paused:
            self.paused = True
            self.pause_event.clear()
            self.pause_start_time = time.time()
            self.show_temp_notification("Recording Paused", 2000)

    def resume_recording_event(self, event=None):
        if self.recording and self.paused:
            self.paused = False
            self.pause_event.set()
            if self.pause_start_time:
                self.total_paused_time += time.time() - self.pause_start_time
            self.pause_start_time = None
            self.show_temp_notification("Recording Resumed", 2000)
            

    def start_recording_gui(self):
        if self.recording:
            messagebox.showwarning("Warning", "Already recording!")
            return
        filename = simpledialog.askstring("Filename", "Enter video filename (leave blank for default):")
        self.recording = True
        self.paused = False
        self.pause_event.set()
        self.total_paused_time = 0
        self.pause_start_time = None
        self.start_time = time.time()
        self.update_timer()
        self.record_thread = threading.Thread(target=self.record_screen, args=(self.folder_name, filename if filename else None))
        self.record_thread.start()
        messagebox.showinfo("Recording", "Recording started. Click 'Pause', 'Resume', or 'Stop Recording' as needed.")

    def pause_recording_gui(self):
        if self.recording and not self.paused:
            self.paused = True
            self.pause_event.clear()
            self.pause_start_time = time.time()
            self.show_temp_notification("Recording Paused", 2000)

    def resume_recording_gui(self):
        if self.recording and self.paused:
            self.paused = False
            self.pause_event.set()
            if self.pause_start_time:
                self.total_paused_time += time.time() - self.pause_start_time
            self.pause_start_time = None
            self.show_temp_notification("Recording Resumed", 2000)

    def stop_recording_gui(self):
        if self.recording:
            self.recording = False
            self.pause_event.set()
            if self.record_thread is not None:
                self.record_thread.join()
            self.timer_label.config(text="Recording Time: 00:00:00")
            self.paused = False
            self.total_paused_time = 0
            self.pause_start_time = None
            messagebox.showinfo("Done", "Recording stopped and saved.")
        else:
            messagebox.showwarning("Warning", "Not currently recording.")

    def update_timer(self):
        if self.recording and self.start_time is not None:
            if self.paused and self.pause_start_time:
                elapsed = int(self.pause_start_time - self.start_time - self.total_paused_time)
            else:
                elapsed = int(time.time() - self.start_time - self.total_paused_time)
            hours = elapsed // 3600
            minutes = (elapsed % 3600) // 60
            seconds = elapsed % 60
            self.timer_label.config(text=f"Recording Time: {hours:02d}:{minutes:02d}:{seconds:02d}")
            self.root.after(1000, self.update_timer)
        else:
            self.timer_label.config(text="Recording Time: 00:00:00")

    def take_screenshot(self, save_folder, filename=None, region=None):
        os.makedirs(save_folder, exist_ok=True)
        if not filename:
            filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        if not filename.lower().endswith('.png'):
            filename += '.png'
        path = os.path.join(save_folder, filename)
        screenshot = pyautogui.screenshot(region=region) if region else pyautogui.screenshot()
        screenshot.save(path)

    def record_screen(self, save_folder, filename=None, fps=20):
        os.makedirs(save_folder, exist_ok=True)
        if not filename:
            filename = f"screen_record_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        if not filename.lower().endswith('.mp4'):
            filename += '.mp4'
        path = os.path.join(save_folder, filename)
        screen_size = pyautogui.size()
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        out = cv2.VideoWriter(path, fourcc, fps, screen_size)

        while self.recording:
            self.pause_event.wait()  # Wait here if paused
            if not self.recording:
                break
            img = pyautogui.screenshot()
            frame = np.array(img)
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            out.write(frame)
        out.release()

class ClipboardDashboard(tk.Toplevel):
    def __init__(self, parent, folder):
        super().__init__(parent)
        self.title("Screenshot Clipboard")
        self.configure(bg="#23272f")
        self.geometry("800x600")
        self.folder = folder
        self.thumbnails = []
        self.create_widgets()
        self.load_screenshots()

    def create_widgets(self):
        # Title frame with refresh button
        title_frame = tk.Frame(self, bg="#23272f")
        title_frame.pack(fill="x", pady=10)

        tk.Label(title_frame, text="Screenshot Clipboard", font=("Segoe UI", 16, "bold"), fg="#ffffff", bg="#23272f").pack(side="left", padx=10)
        tk.Button(title_frame, text="Refresh", command=self.load_screenshots, bg="#43b581", fg="#ffffff", font=("Segoe UI", 10)).pack(side="right", padx=10)

        # Scrollable frame for thumbnails
        self.canvas = tk.Canvas(self, bg="#23272f", highlightthickness=0)
        self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg="#23272f")

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # Bind mousewheel
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)

    def load_screenshots(self):
        # Clear existing thumbnails
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
        self.thumbnails = []

        # Get all PNG files
        if os.path.isdir(self.folder):
            files = [f for f in os.listdir(self.folder) if f.lower().endswith('.png')]
            files.sort(key=lambda x: os.path.getmtime(os.path.join(self.folder, x)), reverse=True)  # Sort by modification time, newest first

            for file in files:
                self.add_thumbnail(file)

    def add_thumbnail(self, filename):
        path = os.path.join(self.folder, filename)
        try:
            img = Image.open(path)
            img.thumbnail((200, 200))  # Create thumbnail
            photo = ImageTk.PhotoImage(img)

            # Frame for each screenshot
            frame = tk.Frame(self.scrollable_frame, bg="#36393f", relief="raised", bd=2)
            frame.pack(pady=5, padx=10, fill="x")

            # Thumbnail label
            img_label = tk.Label(frame, image=photo, bg="#36393f")
            img_label.image = photo  # Keep reference
            img_label.pack(side="left", padx=10, pady=10)

            # Info frame
            info_frame = tk.Frame(frame, bg="#36393f")
            info_frame.pack(side="left", fill="both", expand=True, padx=10, pady=10)

            # Filename
            tk.Label(info_frame, text=filename, font=("Segoe UI", 10, "bold"), fg="#ffffff", bg="#36393f").pack(anchor="w")

            # File path
            tk.Label(info_frame, text=f"Path: {path}", font=("Segoe UI", 9), fg="#b0b3b8", bg="#36393f").pack(anchor="w")

            # File size
            size = os.path.getsize(path)
            size_str = f"{size / 1024:.1f} KB" if size < 1024*1024 else f"{size / (1024*1024):.1f} MB"
            tk.Label(info_frame, text=f"Size: {size_str}", font=("Segoe UI", 9), fg="#b0b3b8", bg="#36393f").pack(anchor="w")

            # Date
            mtime = os.path.getmtime(path)
            date_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
            tk.Label(info_frame, text=f"Date: {date_str}", font=("Segoe UI", 9), fg="#b0b3b8", bg="#36393f").pack(anchor="w")

            # Buttons frame
            btn_frame = tk.Frame(info_frame, bg="#36393f")
            btn_frame.pack(anchor="w", pady=(5, 0))

            tk.Button(btn_frame, text="View", command=lambda p=path: self.view_image(p), bg="#5865f2", fg="#ffffff", font=("Segoe UI", 9)).pack(side="left", padx=(0, 5))
            tk.Button(btn_frame, text="Open Folder", command=lambda p=path: self.open_folder(p), bg="#43b581", fg="#ffffff", font=("Segoe UI", 9)).pack(side="left", padx=(0, 5))
            tk.Button(btn_frame, text="Rename", command=lambda p=path, f=frame, l=img_label, n=filename: self.rename_screenshot(p, f, l, n), bg="#faa61a", fg="#ffffff", font=("Segoe UI", 9)).pack(side="left", padx=(0, 5))
            tk.Button(btn_frame, text="Delete", command=lambda p=path, f=frame: self.delete_screenshot(p, f), bg="#f04747", fg="#ffffff", font=("Segoe UI", 9)).pack(side="left")

        except Exception as e:
            print(f"Error loading {filename}: {e}")

    def view_image(self, path):
        try:
            if os.name == 'nt':  # Windows
                os.startfile(path)
            else:
                subprocess.run(['xdg-open', path])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open image: {e}")

    def open_folder(self, path):
        folder = os.path.dirname(path)
        try:
            if os.name == 'nt':  # Windows
                subprocess.run(['explorer', folder])
            else:
                subprocess.run(['xdg-open', folder])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open folder: {e}")

    def delete_screenshot(self, path, frame):
        if messagebox.askyesno("Confirm Delete", f"Delete {os.path.basename(path)}?"):
            try:
                os.remove(path)
                frame.destroy()
                messagebox.showinfo("Deleted", "Screenshot deleted.")
            except Exception as e:
                messagebox.showerror("Error", f"Could not delete: {e}")

    def rename_screenshot(self, path, frame, img_label, old_filename):
        new_filename = simpledialog.askstring("Rename Screenshot", "Enter new filename:", initialvalue=old_filename)
        if new_filename and new_filename != old_filename:
            if not new_filename.lower().endswith('.png'):
                new_filename += '.png'
            new_path = os.path.join(os.path.dirname(path), new_filename)
            if os.path.exists(new_path):
                messagebox.showerror("Error", "A file with that name already exists.")
                return
            try:
                os.rename(path, new_path)
                # Update the filename label in the UI
                for widget in frame.winfo_children():
                    if isinstance(widget, tk.Frame):  # info_frame
                        for child in widget.winfo_children():
                            if isinstance(child, tk.Label) and child.cget("text") == old_filename:
                                child.config(text=new_filename)
                                break
                        break
                messagebox.showinfo("Renamed", f"Screenshot renamed to {new_filename}.")
            except Exception as e:
                messagebox.showerror("Error", f"Could not rename: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = ScreenCapApp(root)
    root.mainloop()
