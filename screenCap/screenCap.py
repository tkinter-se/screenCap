import os
import threading
from tkinter import simpledialog, messagebox, filedialog
import pyautogui
import cv2
import numpy as np
from datetime import datetime
import tkinter as tk
import time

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
            "Press the 's' key at any time (while this window is focused) to instantly take a full-screen screenshot."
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
        modern_btn("Start Recording", self.start_recording_gui).pack(pady=4)
        modern_btn("Pause Recording", self.pause_recording_gui).pack(pady=4)
        modern_btn("Resume Recording", self.resume_recording_gui).pack(pady=4)
        modern_btn("Stop Recording", self.stop_recording_gui).pack(pady=4)
        modern_btn("Exit", self.on_exit).pack(pady=4)

        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)  # Handle window close

        # Bind 's' key to take a full-screen screenshot
        self.root.bind('<s>', self.take_fullscreen_screenshot_event)
        # Bind 'p' key to pause recording
        self.root.bind('<p>', self.pause_recording_event)
        # Bind 'c' key to resume recording
        self.root.bind('<c>', self.resume_recording_event)

    def set_save_folder(self):
        folder = filedialog.askdirectory(title="Select Folder to Save Captures")
        if folder:
            self.folder_name = folder
            self.folder_label.config(text=f"Save Folder: {self.folder_name}")
            messagebox.showinfo("Folder Set", f"Save folder set to:\n{folder}")

    def on_exit(self):
        if self.recording:
            self.recording = False
            self.pause_event.set()
            if self.record_thread is not None:
                self.record_thread.join()
        self.root.destroy()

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
        self.show_temp_notification("Screenshot taken (full screen, via 's' key).", duration=1000)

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

if __name__ == "__main__":
    root = tk.Tk()
    app = ScreenCapApp(root)
    root.mainloop()
