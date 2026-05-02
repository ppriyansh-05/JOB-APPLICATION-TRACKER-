# main_gui.py - Object-Oriented, Enhanced GUI with ttkbootstrap (Hybrid UI)
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import os, webbrowser, sys
from connectorchecker import mydb # Assuming mydb is defined in connectorchecker.py
import threading
from datetime import datetime 
import subprocess
import mysql.connector # Need this explicitly for connection management

# --- REQUIRED MODULES ---
# NOTE: Ensure these are installed using 'pip install ttkbootstrap reportlab mysql-connector-python'
try:
    import ttkbootstrap as ttk 
    from ttkbootstrap import Style
    
    # Use themed window if ttkbootstrap is available
    def create_window(name):
        return ttk.Window(themename=name)
    # Global flag indicating the full UI is available
    HAS_BOOTSTRAP = True 
except ImportError:
    # Fallback to standard Tkinter (basic UI only)
    def create_window(name):
        root = tk.Tk()
        try:
            ttk.Style().theme_use('clam')
        except:
            pass
        return root
    HAS_BOOTSTRAP = False
    
# Requires ReportLab library for PDF Export
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as pdf_canvas
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

# ---------------------------------------------------
# GLOBAL CONNECTION HELPER (from connectorchecker.py, for reference)
# We need to explicitly define the connection details for thread-safe access
DB_HOST = "localhost"
DB_USER = "root"
DB_PASS = os.getenv("DB_PASSWORD", "")
DB_NAME = "JobApplicationDB" 

def get_new_db_connection():
    """Creates and returns a new, independent database connection."""
    try:
        conn = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASS,
            database=DB_NAME,
            auth_plugin="mysql_native_password"
        )
        return conn
    except mysql.connector.Error as e:
        # Avoid showing messagebox in non-main threads
        if threading.current_thread().name == 'MainThread':
            messagebox.showerror("Connection Error", f"Failed to establish new connection:\n{e}")
        else:
            print(f"Threaded Connection Error: {e}")
        return None

# ---------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------

def clear_unread_results(cursor):
    """Clears any unread result sets left after calling a stored procedure."""
    # FIX: Check if there are results to avoid error on simple SELECTs that don't return multiple sets.
    try:
        if cursor.stored_results:
            for result in cursor.stored_results():
                result.fetchall()
    except:
        pass # Ignore if cursor object doesn't support stored_results property

def execute_db_operation(func, *args, error_title="Database Error", use_dict_cursor=False):
    """
    Wrapper for executing database functions. Uses a fresh connection 
    for thread safety and manages the full lifecycle (connect, commit, close).
    """
    conn = get_new_db_connection()
    if not conn: return None
    
    cursor = conn.cursor(dictionary=use_dict_cursor, buffered=True)
    try:
        result = func(cursor, *args)
        clear_unread_results(cursor)
        conn.commit()
        return result
    except Exception as e:
        # Only show error box if we are reasonably sure we are in the main thread
        if threading.current_thread().name == 'MainThread':
            messagebox.showerror(error_title, str(e))
        else:
            print(f"Threaded DB Error ({error_title}): {e}")
            
        # Attempt rollback on failure
        try: conn.rollback() 
        except: pass
        return None
    finally:
        cursor.close()
        conn.close()

def delete_application(cursor, tree, app_id):
    """Deletes application records using a cursor."""
    # Deletes related interviews first due to foreign key constraints
    cursor.execute("DELETE FROM Interview WHERE AppID=%s", (app_id,))
    cursor.execute("DELETE FROM Application WHERE AppID=%s", (app_id,))
    return True # Success

def delete_job(cursor, tree, job_id):
    """Deletes job records using a cursor."""
    # Deletes dependent records due to foreign key constraints
    cursor.execute("DELETE FROM Job_Skill WHERE JobID=%s", (job_id,))
    cursor.execute("DELETE FROM Application WHERE JobID=%s", (job_id,))
    cursor.execute("DELETE FROM Job WHERE JobID=%s", (job_id,))
    return True # Success

# ---------------------------------------------------
# CUSTOM MODAL DIALOGS (Bootstrap Toplevel)
# ---------------------------------------------------
class CustomDialog:
    # Colors for manual elements (fallback/custom styling)
    ACCENT_RED = "#DC3545"
    BLUE = "#0A66C2"

    @staticmethod
    def _create_dialog(master, title, message, kind, buttons):
        if HAS_BOOTSTRAP:
            # FIX: Toplevel constructor takes 'title' as a positional argument if not explicitly passed as a keyword
            win = ttk.Toplevel(master, size=(400, 180), transient=master) 
            win.title(title) 
            btn_style = ttk.Button
            frame_style = ttk.Frame
        else:
            # Fallback for standard Tkinter (Basic/Unthemed)
            win = tk.Toplevel(master)
            win.title(title)
            win.geometry("400x180")
            btn_style = tk.Button
            frame_style = tk.Frame
            win.config(bg='white') # Basic white background fallback

        win.grab_set()
        win.resizable(False, False)

        frame = frame_style(win, padding=15)
        frame.pack(fill="both", expand=True)

        icon_text = "❌" if kind == 'error' else "ⓘ"
        
        # Use simple label for cross-compatibility
        tk.Label(frame, text=f"{icon_text} {title}", font=("Segoe UI", 14, "bold"), 
                 fg=CustomDialog.BLUE if kind == 'info' else CustomDialog.ACCENT_RED).pack(pady=5)
        tk.Label(frame, text=message, font=("Segoe UI", 10)).pack(padx=20, pady=5)
        
        btn_frame = frame_style(frame)
        btn_frame.pack(pady=10)
        
        result = None
        
        for text, command, style in buttons:
            def handler(val=command):
                nonlocal result
                result = val
                win.destroy()
            
            if HAS_BOOTSTRAP:
                btn_style(btn_frame, text=text, command=handler, bootstyle=style, width=8).pack(side=tk.LEFT, padx=5)
            else:
                # Basic Tkinter button fallback styling
                bg_color = CustomDialog.BLUE if style == 'info' or style == 'primary' else CustomDialog.ACCENT_RED
                btn_style(btn_frame, text=text, command=handler, bg=bg_color, fg='white', width=8, relief='flat').pack(side=tk.LEFT, padx=5)

        master.wait_window(win)
        return result

    @staticmethod
    def show_info(master, title, message):
        CustomDialog._create_dialog(master, title, message, 'info', [("OK", None, "info")])

    @staticmethod
    def ask_yes_no(master, title, message):
        return CustomDialog._create_dialog(master, title, message, 'warning', [
            ("Yes", True, "danger"), 
            ("No", False, "secondary")
        ])

# ---------------------------------------------------
# MAIN APPLICATION CLASS
# ---------------------------------------------------
class JobTrackerApp:
    def __init__(self, master, role, user_id, linked_id):
        self.master = master
        self.role = role
        self.user_id = user_id
        self.linked_id = linked_id
        
        # Determine theme access
        if HAS_BOOTSTRAP:
            # Safely retrieve theme name from the style object
            self.current_theme_name = master.style.theme_use()
            # DEFINE STYLES GLOBALLY FOR THE CLASS INSTANCE
            self.FrameStyle = ttk.Frame
            self.LabelStyle = ttk.Label
            self.ButtonStyle = ttk.Button
            self.EntryStyle = ttk.Entry
        else:
            self.current_theme_name = "default"
            # DEFINE STYLES GLOBALLY FOR THE CLASS INSTANCE (Fallback)
            self.FrameStyle = tk.Frame
            self.LabelStyle = tk.Label
            self.ButtonStyle = tk.Button
            self.EntryStyle = tk.Entry # Fallback to standard Tkinter Entry

        
        master.title(f"Dashboard - {role.title()}")
        master.geometry("1200x720")
        
        # Initialize filter entry widget placeholder (for non-TclError safety)
        self.job_title_filter_entry = None
        self.unread_count_label = None # For Notification badge
        self._last_job_filter = "" # Initialize filter state

        # Set up UI components
        self.setup_layout()
        self.apply_theme_colors() # Apply colors that ttkbootstrap doesn't handle (like header BG)
        
        # Load default view (WELCOME SCREEN)
        self.run_with_loading(lambda: (self.view_welcome(), self.fetch_unread_count()))


    # ===================================================
    # NOTIFICATION AND UTILITY METHODS (Must be defined first)
    # ===================================================
    
    def fetch_unread_count(self):
        """Fetches the number of unread notifications for the current user."""
        if not self.user_id: return 0

        def fetch_action(cursor):
            cursor.execute("SELECT COUNT(*) FROM Notification WHERE UserID=%s AND IsRead=FALSE", (self.user_id,))
            return cursor.fetchone()[0]

        count = execute_db_operation(fetch_action, error_title="Notification Fetch Error")
        
        if count is not None:
            self.master.after(0, lambda: self._update_notification_badge(count))
        return count

    def _update_notification_badge(self, count):
        """Updates the visible badge count in the header."""
        if self.unread_count_label:
            if count > 0:
                self.unread_count_label.config(text=str(count), foreground="white", background=CustomDialog.ACCENT_RED)
                if HAS_BOOTSTRAP:
                    self.notification_btn.config(bootstyle="danger")
            else:
                bg_color = self.header['bg'] if HAS_BOOTSTRAP else 'SystemButtonFace' 
                self.unread_count_label.config(text="", background=bg_color)
                if HAS_BOOTSTRAP:
                    self.notification_btn.config(bootstyle="secondary-outline")
                
    def show_notifications_modal(self):
        """Displays a modal listing all notifications and marks them as read."""
        def fetch_notifications(cursor):
            # Orders by CreatedAt DESC which is optimized by an index on UserID
            cursor.execute("SELECT NotificationID, Title, Message, IsRead, CreatedAt FROM Notification WHERE UserID=%s ORDER BY CreatedAt DESC", (self.user_id,))
            return cursor.fetchall()
        
        notifications = execute_db_operation(fetch_notifications, error_title="Notifications Load Error", use_dict_cursor=True)
        if not notifications:
            return CustomDialog.show_info(self.master, "Notifications", "You have no notifications.")

        win = ttk.Toplevel(self.master, size=(700, 450), transient=self.master)
        win.title("Your Notifications")
        
        frame = ttk.Frame(win, padding=15)
        frame.pack(fill="both", expand=True)
        
        # Treeview setup
        cols = ("Title", "Message", "Time", "Read")
        tree = self._create_treeview(frame, cols)
        
        for row in notifications:
            tag = 'read' if row['IsRead'] else 'unread'
            tree.insert('', tk.END, values=(
                row['Title'], row['Message'][:50] + "...", 
                row['CreatedAt'].strftime('%b %d, %H:%M'), 
                'Yes' if row['IsRead'] else 'NO'
            ), tags=(tag,))
        
        # Configure tags for styling (e.g., highlighting unread messages)
        tree.tag_configure('unread', font=('Segoe UI', 10, 'bold'))

        # Mark as read action
        def mark_as_read(event):
            selected = tree.focus()
            if not selected: return
            
            selected_values = tree.item(selected, 'values')
            if not selected_values: return
            
            # Since NotificationID is not in the tree, we need to re-query or pass the ID, 
            # for safety, let's use the DB query structure again:
            try:
                # Find the corresponding database notification ID from the fetched list
                item_index = tree.index(selected)
                notification_id = notifications[item_index]['NotificationID']
            except (ValueError, IndexError):
                 CustomDialog.show_info(win, "Error", "Could not identify the notification.")
                 return
            
            def db_action(cursor):
                cursor.execute("UPDATE Notification SET IsRead=TRUE WHERE NotificationID=%s", (notification_id,))
                return True
            
            if execute_db_operation(db_action, error_title="Mark Read Failed"):
                self.master.after(0, lambda: self.fetch_unread_count())
                tree.item(selected, tags=('read',)) # Visually update the row

        tree.bind('<Double-1>', mark_as_read)
        
        self.LabelStyle(frame, text="Double-click to mark as read.", bootstyle="secondary").pack(pady=5)


    # ===================================================
    # UI SETUP AND CORE METHODS 
    # ===================================================

    def setup_layout(self):
        # --- HEADER FRAME ---
        header_kwargs = {"height": 60, "bootstyle": "primary"} if HAS_BOOTSTRAP else {"height": 60, "bg": "#283E4A"}
        self.header = self.FrameStyle(self.master, **header_kwargs)
        self.header.pack(fill="x")
        
        # --- Common Label Arguments ---
        MAIN_TITLE_FONT = ("Segoe UI", 18, "bold")
        SUBTITLE_FONT = ("Segoe UI", 12)
        SIDEBAR_TITLE_FONT = ("Segoe UI", 12, "bold")
        
        # Args for labels packed LEFT (Title/Subtitle)
        left_label_kwargs = {"bootstyle": "inverse-primary"} if HAS_BOOTSTRAP else {"foreground": "white"}
        
        # Fallback colors if bootstrap fails
        if not HAS_BOOTSTRAP:
            left_label_kwargs["bg"] = "#283E4A"
            
        # 1. Main Title
        self.LabelStyle(self.header, text="Job Application Tracker", font=MAIN_TITLE_FONT, **left_label_kwargs).pack(side=tk.LEFT, padx=20)
        
        # 2. Subtitle (Role Mode)
        self.LabelStyle(self.header, text=f"({self.role.title()} Mode)", font=SUBTITLE_FONT, **left_label_kwargs).pack(side=tk.LEFT)

        # 3. Logout Button (Pack RIGHT first)
        self.ButtonStyle(self.header, text="Logout", command=self.logout, bootstyle="danger" if HAS_BOOTSTRAP else None, width=10).pack(side=tk.RIGHT, padx=10, pady=10)
        
        # 4. Notification Button (Bell Icon)
        self.notification_btn = self.ButtonStyle(self.header, text="🔔", command=self.show_notifications_modal, bootstyle="secondary-outline" if HAS_BOOTSTRAP else None, width=3)
        self.notification_btn.pack(side=tk.RIGHT, padx=10, pady=10)
        
        # 5. Theme Toggle Button Setup (Pack RIGHT third)
        self.theme_btn = self.ButtonStyle(self.header, text="🌙", command=self.toggle_dark_mode, bootstyle="secondary-outline" if HAS_BOOTSTRAP else None, width=3)
        self.theme_btn.pack(side=tk.RIGHT, padx=5, pady=10)
        
        # 6. Header Spacer (Fills remaining space, prevents white box)
        spacer_kwargs = {"bootstyle": "primary"} if HAS_BOOTSTRAP else {"bg": "#0A66C2"}
        self.FrameStyle(self.header, **spacer_kwargs).pack(side=tk.LEFT, fill="x", expand=True)

        # 7. Notification Badge (Placed after button creation for proper stacking)
        # Using a bare Tk Label for precise placement over the button
        if HAS_BOOTSTRAP:
            self.unread_count_label = tk.Label(self.header, text="", font=('Arial', 8, 'bold'), fg='white', bg='red')
            self.unread_count_label.place(in_=self.notification_btn, x=25, y=5, anchor="center") # Place relative to the bell
        
        # --- SIDEBAR FRAME ---
        sidebar_kwargs = {"width": 220, "bootstyle": "dark"} if HAS_BOOTSTRAP else {"width": 220, "bg": "#283E4A"}
        self.sidebar = self.FrameStyle(self.master, **sidebar_kwargs)
        self.sidebar.pack(side=tk.LEFT, fill="y")
        
        # 3. Sidebar Menu Title
        sidebar_title_kwargs = {"foreground": "white", "bootstyle": "secondary-inverse"}
        if not HAS_BOOTSTRAP:
            sidebar_title_kwargs["bg"] = "#283E4A"

        self.LabelStyle(self.sidebar, text="MENU", font=SIDEBAR_TITLE_FONT, **sidebar_title_kwargs).pack(pady=(20, 10))
        
        self.setup_sidebar_buttons()

        # --- CONTENT FRAME (Main Work Area) ---
        self.content_frame = self.FrameStyle(self.master)
        self.content_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=10, pady=10)

        # --- STATUS BAR (Loading Indicator) ---
        self.status_bar = ttk.Label(self.master, text="Ready", anchor=tk.W, font=("Segoe UI", 9), bootstyle="default" if HAS_BOOTSTRAP else None)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def setup_sidebar_buttons(self):
        # NOTE: ButtonStyle is now self.ButtonStyle
        
        buttons = [
            ("🏢 Companies", self.view_companies),
            ("👥 Recruiters", self.view_recruiters),
            ("👤 Applicants", self.view_applicants), # Method is defined below
            ("💼 Jobs", self.view_jobs),
            ("📬 Applications", self.view_applications),
            ("💡 Job Skills", self.view_job_skills), 
        ]
        
        if self.role == "applicant":
            buttons.append(("🖼️ My Profile", self.view_my_profile))
            
        # Role check for Admin/Recruiter features
        if self.role in ("admin", "recruiter"):
            buttons.append(("📅 View Interviews", self.view_interviews))
            buttons.append(("📊 Reports & Insights", self.show_reports))
        
        for text, command in buttons:
            # Hide non-applicant directory views from applicant users
            if text in ["👥 Recruiters", "🏢 Companies", "👤 Applicants"] and self.role == "applicant": 
                 continue 

            # FIX: Use 'info' bootstyle for consistent, high-contrast button look on the dark sidebar
            if HAS_BOOTSTRAP:
                self.ButtonStyle(self.sidebar, text=text, command=lambda cmd=command: self.run_with_loading(cmd), 
                               bootstyle="info", width=25).pack(pady=5, padx=10)
            else:
                # Simple Tkinter button fallback
                self.ButtonStyle(self.sidebar, text=text, command=lambda cmd=command: self.run_with_loading(cmd), 
                               bg="#0A66C2", fg="white", width=25, relief='flat').pack(pady=5, padx=10)
            
        if HAS_BOOTSTRAP:
            self.ButtonStyle(self.sidebar, text="👋 Exit", command=self.master.quit, bootstyle="danger", width=25).pack(pady=(50, 5), padx=10)
        else:
            self.ButtonStyle(self.sidebar, text="👋 Exit", command=self.master.quit, bg="#DC3545", fg="white", width=25, relief='flat').pack(pady=(50, 5), padx=10)


    def apply_theme_colors(self):
        if HAS_BOOTSTRAP:
            # Check for the dark theme name ('darkly' is the standard complementary theme)
            if self.current_theme_name == "darkly": 
                 self.theme_btn.config(text="☀️")
            else:
                 self.theme_btn.config(text="🌙")
        else:
            pass

    
    def toggle_dark_mode(self):
        if HAS_BOOTSTRAP:
            # FIX: Use 'darkly' as the guaranteed dark theme name for reliable switching
            # The current theme might be 'cosmo' or 'darkly'
            if self.current_theme_name == "cosmo":
                self.current_theme_name = "darkly"
            else:
                self.current_theme_name = "cosmo"

            self.master.style.theme_use(self.current_theme_name)
            self.apply_theme_colors()
            
            if hasattr(self, 'current_view_func'):
                self.run_with_loading(self.current_view_func)
        else:
            messagebox.showinfo("Theme Switch", "Theme switching is only available with 'ttkbootstrap' installed.")


    def logout(self):
        self.master.destroy()
        python_exec = sys.executable
        login_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "login_gui.py")
        subprocess.Popen([python_exec, login_path])

    def run_with_loading(self, func, *args, **kwargs):
        """
        Executes a function in a separate thread and shows a loading indicator.
        *args and **kwargs are passed to the function being executed in the thread.
        """
        def task():
            try:
                func(*args, **kwargs)
            finally:
                # Update status bar in the main thread using master.after
                if HAS_BOOTSTRAP:
                    self.master.after(500, lambda: self.status_bar.config(text="Ready", bootstyle="default"))
                else:
                    self.master.after(500, lambda: self.status_bar.config(text="Ready"))
        
        if HAS_BOOTSTRAP:
            self.status_bar.config(text="Processing database request...", bootstyle="primary")
        else:
            self.status_bar.config(text="Processing database request...")
            
        # Store the function (without arguments) for reload, if possible
        if not args and not kwargs:
             self.current_view_func = func 
        else:
            self.current_view_func = lambda: func(*args, **kwargs)

        threading.Thread(target=task).start()

    def clear_content_frame(self):
        for w in self.content_frame.winfo_children():
            w.destroy()

    def setup_header(self, title):
        self.clear_content_frame()
        # NOTE: LabelStyle is now self.LabelStyle
        
        if HAS_BOOTSTRAP:
            self.LabelStyle(self.content_frame, text=title, font=("Segoe UI", 16, "bold"), bootstyle="primary").pack(pady=10)
        else:
            self.LabelStyle(self.content_frame, text=title, font=("Segoe UI", 16, "bold"), fg="#0A66C2").pack(pady=10)


    def _create_treeview(self, frame, columns):
        # NOTE: FrameStyle is now self.FrameStyle
        
        tree_frame = self.FrameStyle(frame)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        v_scrollbar = ttk.Scrollbar(tree_frame, orient="vertical")
        v_scrollbar.pack(side="right", fill="y")
        
        h_scrollbar = ttk.Scrollbar(tree_frame, orient="horizontal")
        h_scrollbar.pack(side="bottom", fill="x")

        if HAS_BOOTSTRAP:
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", 
                                 yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set, 
                                 selectmode="browse", bootstyle="primary", style="Treeview")
        else:
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", 
                                 yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set, 
                                 selectmode="browse")
            # Apply default Tkinter styling
            style = ttk.Style()
            style.configure("Treeview.Heading", font=('Segoe UI', 10, 'bold'))

        tree.pack(fill="both", expand=True)

        v_scrollbar.config(command=tree.yview)
        h_scrollbar.config(command=tree.xview)

        for col in columns: tree.heading(col, text=col)
        
        return tree

    # ===================================================
    # VIEW METHODS (Needed before setup_sidebar_buttons completes)
    # ===================================================
    
    # --- NEW: Welcome View ---
    def view_welcome(self):
        self.clear_content_frame()
        # Fetch username dynamically for a personalized welcome
        
        def fetch_name(cursor):
            # Admin role: Use Username
            if self.role == 'admin':
                cursor.execute("SELECT Username FROM User WHERE UserID=%s", (self.user_id,))
                result = cursor.fetchone()
                return result['Username'] if result else self.role.title()
                
            # Recruiter role: Fetch name from Recruiter table
            elif self.role == 'recruiter' and self.linked_id:
                cursor.execute("SELECT Name FROM Recruiter WHERE RecruiterID=%s", (self.linked_id,))
                result = cursor.fetchone()
                return result['Name'] if result else self.role.title()
            
            # Applicant role: Fetch name from Applicant table
            elif self.role == 'applicant' and self.linked_id:
                cursor.execute("SELECT Name FROM Applicant WHERE ApplicantID=%s", (self.linked_id,))
                result = cursor.fetchone()
                return result['Name'] if result else self.role.title()
            
            return self.role.title()

        # Execute the fetch operation
        username = execute_db_operation(fetch_name, error_title="Name Fetch Error", use_dict_cursor=True) or self.role.title()
        
        welcome_frame = self.FrameStyle(self.content_frame, padding=50)
        welcome_frame.pack(fill="both", expand=True)

        self.LabelStyle(welcome_frame, text=f"Welcome back, {username}!", font=("Segoe UI", 24, "bold"), bootstyle="primary").pack(pady=20)
        self.LabelStyle(welcome_frame, text="Use the menu on the left to navigate the Job Application Tracker.", font=("Segoe UI", 14)).pack(pady=10)
        self.LabelStyle(welcome_frame, text=f"You are currently logged in as a {self.role.upper()} user.", font=("Segoe UI", 12)).pack(pady=5)
        
        # Display actionable items based on role
        if self.role == 'applicant':
            self.LabelStyle(welcome_frame, text="ACTION: View 'Jobs' to find new openings or 'Applications' to check status.", font=("Segoe UI", 10)).pack(pady=15)
        if self.role in ('recruiter', 'admin'):
            self.LabelStyle(welcome_frame, text="ACTION: Check 'Applications' and 'View Interviews' for pending items.", font=("Segoe UI", 10)).pack(pady=15)
        
        # Ensure the welcome view is marked as the current view for theme toggle reload
        self.current_view_func = self.view_welcome 


    # --- VIEW: Companies ---
    def view_companies(self):
        self.setup_header("Companies Directory")
        
        def fetch_action(cursor):
            cursor.execute("SELECT CompanyID, CompanyName, Location FROM Company")
            return cursor.fetchall()
            
        data = execute_db_operation(fetch_action, error_title="Companies Load Error", use_dict_cursor=True)
        if not data: return

        tree = self._create_treeview(self.content_frame, ("ID", "Name", "Location"))
        for row in data: tree.insert("", tk.END, values=(row['CompanyID'], row['CompanyName'], row['Location']))
        tree.column("ID", width=50, stretch=tk.NO)

    # --- VIEW: Recruiters ---
    def view_recruiters(self):
        self.setup_header("Recruiters Directory")
        
        def fetch_action(cursor):
            cursor.execute("""
                SELECT r.RecruiterID, r.Name, r.Email, c.CompanyName 
                FROM Recruiter r JOIN Company c ON r.CompanyID=c.CompanyID
            """)
            return cursor.fetchall()

        data = execute_db_operation(fetch_action, error_title="Recruiters Load Error", use_dict_cursor=True)
        if not data: return

        tree = self._create_treeview(self.content_frame, ("ID", "Name", "Email", "Company"))
        for row in data: tree.insert("", tk.END, values=(row['RecruiterID'], row['Name'], row['Email'], row['CompanyName']))
        tree.column("ID", width=50, stretch=tk.NO)
        
    # --- VIEW: Applicants (Needed for the fix) ---
    def view_applicants(self):
        self.setup_header("Applicants Directory")
        
        def fetch_action(cursor):
            cursor.execute("SELECT ApplicantID, Name, Email, Phone, Resume FROM Applicant")
            return cursor.fetchall()

        data = execute_db_operation(fetch_action, error_title="Applicants Load Error", use_dict_cursor=True)
        if not data: return

        cols = ("ID", "Name", "Email", "Phone", "Resume Path")
        tree = self._create_treeview(self.content_frame, cols)
        
        for row in data:
            resume_file = os.path.basename(row['Resume']) if row['Resume'] else "N/A"
            tree.insert("", tk.END, values=(row['ApplicantID'], row['Name'], row['Email'], row['Phone'], resume_file))
        tree.column("ID", width=50, stretch=tk.NO)
        
        # BINDING: Enable resume fetching on double-click (Admin/Recruiter only)
        if self.role in ('admin', 'recruiter'):
            tree.bind("<Double-1>", self._open_applicant_resume)


    def _open_applicant_resume(self, event):
        """Fetches the resume path for the selected applicant and attempts to open the file."""
        if self.role not in ('admin', 'recruiter'):
            return CustomDialog.show_info(self.master, "Access Denied", "You are not authorized to view resumes.")

        # Get the treeview widget that triggered the event
        tree = event.widget
        selected_item = tree.focus()
        if not selected_item: return

        # Applicant ID is the first column
        app_id = tree.item(selected_item)["values"][0]

        def fetch_resume_path(cursor):
            cursor.execute("SELECT Resume FROM Applicant WHERE ApplicantID=%s", (app_id,))
            result = cursor.fetchone()
            return result[0] if result else None

        resume_path = execute_db_operation(fetch_resume_path, error_title="Resume Fetch Error")

        if resume_path:
            abs_path = os.path.abspath(resume_path)
            
            # Check if the file exists on the local file system
            if os.path.exists(abs_path):
                try:
                    if sys.platform.startswith('win'):
                        os.startfile(abs_path)
                    else:
                        webbrowser.open('file://' + abs_path)
                except Exception as e:
                    CustomDialog.show_info(self.master, "Open Error", f"Could not open file:\n{e}")
            else:
                CustomDialog.show_info(self.master, "File Not Found", f"Resume file not found at the recorded path:\n{abs_path}")
        else:
            CustomDialog.show_info(self.master, "Missing Data", "No resume path recorded for this applicant.")


    # --- VIEW: Jobs (With Filter Bar) ---
    def view_jobs(self):
        self.setup_header("Job Listings")
        
        # Filter Bar Frame (recreated every time)
        filter_frame = self.FrameStyle(self.content_frame, padding=10, bootstyle="default" if HAS_BOOTSTRAP else None)
        filter_frame.pack(fill="x", padx=10, pady=5)
        
        self.LabelStyle(filter_frame, text="Filter by Title:", bootstyle="secondary" if HAS_BOOTSTRAP else None).pack(side=tk.LEFT, padx=5)
        
        # Create new Entry widget reference every time
        self.job_title_filter_entry = ttk.Entry(filter_frame, width=30)
        self.job_title_filter_entry.pack(side=tk.LEFT, padx=10)
        
        # Preserve old filter text if available
        if hasattr(self, '_last_job_filter'):
            self.job_title_filter_entry.insert(0, self._last_job_filter)
        else:
            self._last_job_filter = "" # Initialize empty state

        # Re-fetch button to apply filter
        def apply_filter_action():
            # SAFE ACCESS: Get value in the main thread
            filter_text = self.job_title_filter_entry.get().strip()
            self._last_job_filter = filter_text # Store filter text
            # Pass value to the threaded method
            self.run_with_loading(self._fetch_jobs, filter_text)
            
        if HAS_BOOTSTRAP:
            self.ButtonStyle(filter_frame, text="Apply Filter", command=apply_filter_action, bootstyle="primary").pack(side=tk.LEFT, padx=10)
        else:
            self.ButtonStyle(filter_frame, text="Apply Filter", command=apply_filter_action, bg="#0A66C2", fg="white", relief='flat').pack(side=tk.LEFT, padx=10)

        self.job_tree = None
        
        # Initial call: use last filter value
        self.run_with_loading(self._fetch_jobs, self._last_job_filter)

        # BUTTONS FRAME for job actions (created after job_tree exists)
        action_frame = self.FrameStyle(self.content_frame)
        action_frame.pack(pady=10)

        # Admin/Recruiter delete job button (Role-based access check)
        if self.role in ("admin", "recruiter"):
            if HAS_BOOTSTRAP:
                self.ButtonStyle(action_frame, text="🗑️ Delete Job", command=lambda: self.confirm_delete_job(), bootstyle="danger").pack(side=tk.LEFT, padx=10)
            else:
                self.ButtonStyle(action_frame, text="🗑️ Delete Job", command=lambda: self.confirm_delete_job(), bg="#DC3545", fg="white", relief='flat').pack(side=tk.LEFT, padx=10)

        # Applicant Apply for Job button (Role-based access check)
        if self.role == "applicant":
            def apply_job_action():
                sel = self.job_tree.focus()
                if not sel: return CustomDialog.show_info(self.master, "Select Job", "Please select a job first.")
                job_id = self.job_tree.item(sel)["values"][0]
                
                def db_action(cursor):
                    # Check if already applied
                    cursor.execute("SELECT COUNT(*) FROM Application WHERE ApplicantID=%s AND JobID=%s", (self.linked_id, job_id))
                    if cursor.fetchone()[0] > 0:
                        return "ALREADY_APPLIED"
                    
                    # Insert new application
                    cursor.execute("INSERT INTO Application (ApplicantID, JobID, Status, DateApplied) VALUES (%s, %s, %s, CURDATE())",
                                     (self.linked_id, job_id, "Pending"))
                    return True
                
                result = execute_db_operation(db_action, error_title="Application Error")
                
                if result == "ALREADY_APPLIED":
                    return CustomDialog.show_info(self.master, "Already Applied", "You have already submitted an application for this job.")
                elif result is True:
                    CustomDialog.show_info(self.master, "Success", "Application submitted successfully!")
                    self.run_with_loading(self.view_applications) # Show application status immediately

            if HAS_BOOTSTRAP:
                self.ButtonStyle(action_frame, text="✅ Apply for Selected Job", command=apply_job_action, bootstyle="success").pack(side=tk.LEFT, padx=10)
            else:
                self.ButtonStyle(action_frame, text="✅ Apply for Selected Job", command=apply_job_action, bg="#27AE60", fg="white", relief='flat').pack(side=tk.LEFT, padx=10)


    def confirm_delete_job(self):
        sel = self.job_tree.focus()
        if not sel: return CustomDialog.show_info(self.master, "Select Item", "Select a job first.")
        job_id = self.job_tree.item(sel)["values"][0]
        
        if CustomDialog.ask_yes_no(self.master, "Confirm Delete", f"Delete Job ID {job_id}? This will remove all linked applications."):
            
            def db_action(cursor):
                return delete_job(cursor, self.job_tree, job_id)

            if execute_db_operation(db_action, error_title="Delete Job Error"):
                CustomDialog.show_info(self.master, "Success", f"Job {job_id} deleted successfully.")
                self.run_with_loading(self._fetch_jobs, self._last_job_filter) # Reload with last filter value

    def _fetch_jobs(self, title_filter=""):
        """Fetches jobs based on current filters and redraws the Treeview."""
        
        # Destroy previous treeview if it exists
        if hasattr(self, 'job_tree') and self.job_tree and self.job_tree.winfo_exists(): 
            self.job_tree.master.destroy() 
            self.job_tree = None

        cols = ("JobID", "Title", "Company", "Location", "PostedDate", "RecruiterID")
        self.job_tree = self._create_treeview(self.content_frame, cols)
        self.job_tree.column("RecruiterID", width=0, stretch=tk.NO) 
        self.job_tree.column("JobID", width=60, stretch=tk.NO)

        query = "SELECT JobID, Title, CompanyName, CompanyLocation, PostedDate, RecruiterID FROM JobRecruiterDetails"
        params = []
        where_clauses = []
        
        # Filter for the Recruiter's jobs (Role-based data filtering)
        if self.role == "recruiter" and self.linked_id:
            where_clauses.append("RecruiterID=%s")
            params.append(self.linked_id)

        if title_filter:
            # Uses LIKE for flexibility, optimized by an index on Title
            where_clauses.append("Title LIKE %s")
            params.append(f"%{title_filter}%")

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        
        def fetch_action(cursor):
            cursor.execute(query, params)
            return cursor.fetchall()
            
        data = execute_db_operation(fetch_action, error_title="Jobs Load Error", use_dict_cursor=True)
        if not data: return

        for row in data:
            self.job_tree.insert("", tk.END, values=(
                row['JobID'], row['Title'], row['CompanyName'], row['CompanyLocation'], 
                row['PostedDate'], row['RecruiterID']
            ))

    # --- NEW VIEW: Job Skills ---
    def view_job_skills(self):
        """Displays job titles and their required skills from vw_JobSkills."""
        self.setup_header("Job Skills Directory")
        
        def fetch_action(cursor):
            # Query the new view
            cursor.execute("SELECT JobID, Job_Title, Required_Skill FROM vw_JobSkills")
            return cursor.fetchall()

        data = execute_db_operation(fetch_action, error_title="Job Skills Load Error", use_dict_cursor=True)
        if not data: return
        
        # NOTE: Columns match the view's output
        cols = ("JobID", "Job Title", "Required Skill")
        tree = self._create_treeview(self.content_frame, cols)
        tree.column("JobID", width=60, stretch=tk.NO)

        for row in data:
            # Use tuple(row.values()) for generic data insertion from dict cursor
            tree.insert("", tk.END, values=(row['JobID'], row['Job_Title'], row['Required_Skill']))
            

    # --- VIEW: Applications (Uses Stored Procedure and View) ---
    def view_applications(self):
        self.setup_header("Application Tracker")
        
        query = "SELECT AppID, ApplicantName, JobTitle, Status, DateApplied FROM ApplicationTrackingSummary"
        params = []
        # Filter applications based on role (Role-based data filtering)
        if self.role == "applicant" and self.linked_id:
            query += " WHERE ApplicantID=%s"
            params = [self.linked_id]
        elif self.role == "recruiter" and self.linked_id:
             query += " WHERE RecruiterID=%s"
             params = [self.linked_id]
             
        def fetch_action(cursor):
            cursor.execute(query, params)
            return cursor.fetchall()

        data = execute_db_operation(fetch_action, error_title="Applications Load Error", use_dict_cursor=True)
        if not data: return

        cols = ("AppID", "Applicant", "JobTitle", "Status", "DateApplied")
        tree = self._create_treeview(self.content_frame, cols)
        for row in data: tree.insert("", tk.END, values=(row['AppID'], row['ApplicantName'], row['JobTitle'], row['Status'], row['DateApplied']))

        # Update and Delete buttons only visible to admin/recruiter (Role-based access check)
        if self.role in ("recruiter", "admin"):
            def update_status_modal():
                sel = tree.focus()
                if not sel: return CustomDialog.show_info(self.master, "Select Item", "Select an application first.")
                app_id = tree.item(sel)["values"][0]
                
                # Use Toplevel from ttkbootstrap for themed appearance
                win = ttk.Toplevel(self.master, size=(350, 200), transient=self.master)
                win.title("Update Status")
                
                # NOTE: FrameStyle, LabelStyle, ButtonStyle now accessible via self.
                frame = self.FrameStyle(win, padding=15)
                frame.pack(fill="both", expand=True)

                self.LabelStyle(frame, text="Select new status:", font=("Segoe UI", 11, "bold")).pack(pady=10)
                
                status_var = tk.StringVar(value="Pending")
                opts = ["Pending", "Under Review", "Shortlisted", "Interview Scheduled", "Hired", "Rejected"]
                opt = ttk.Combobox(frame, textvariable=status_var, values=opts, state="readonly", width=30)
                opt.pack(pady=5)
                
                def save():
                    new_status = status_var.get()
                    if new_status not in opts: return CustomDialog.show_info(self.master, "Invalid status.", "Please select a valid status.")
                    
                    def db_action(cursor):
                        cursor.callproc('UpdateApplicationStatus', (app_id, new_status))
                        return True
                    
                    if execute_db_operation(db_action, error_title="Status Update Failed"):
                        win.destroy()
                        self.run_with_loading(self.view_applications)
                        CustomDialog.show_info(self.master, "Success", f"Status for AppID {app_id} updated.")

                if HAS_BOOTSTRAP:
                    self.ButtonStyle(frame, text="Save Status", bootstyle="success", command=save, width=15).pack(pady=10)
                else:
                    self.ButtonStyle(frame, text="Save Status", bg="#27AE60", fg="white", command=save, width=15, relief='flat').pack(pady=10)


            btn_frame = self.FrameStyle(self.content_frame) # FIX: Use self.FrameStyle here
            btn_frame.pack(pady=15)
            
            if HAS_BOOTSTRAP:
                ttk.Button(btn_frame, text="🔄 Update Status", bootstyle="primary", command=update_status_modal).pack(side=tk.LEFT, padx=10)
                ttk.Button(btn_frame, text="🗑️ Delete Application", bootstyle="danger", command=lambda: self.confirm_delete_application(tree)).pack(side=tk.LEFT, padx=10)
            else:
                tk.Button(btn_frame, text="🔄 Update Status", bg="#0A66C2", fg="white", relief='flat', command=update_status_modal).pack(side=tk.LEFT, padx=10)
                tk.Button(btn_frame, text="🗑️ Delete Application", bg="#DC3545", fg="white", relief='flat', command=lambda: self.confirm_delete_application(tree)).pack(side=tk.LEFT, padx=10)


    def confirm_delete_application(self, tree):
        sel = tree.focus()
        if not sel: return CustomDialog.show_info(self.master, "Select Item", "Select an application first.")
        app_id = tree.item(sel)["values"][0]

        if CustomDialog.ask_yes_no(self.master, "Confirm Delete", f"Delete Application ID {app_id}? This is permanent."):
            
            def db_action(cursor):
                return delete_application(cursor, tree, app_id)

            if execute_db_operation(db_action, error_title="Delete Application Error"):
                CustomDialog.show_info(self.master, "Success", f"Application {app_id} deleted successfully.")
                self.run_with_loading(self.view_applications)

    # --- VIEW: Interviews ---
    def view_interviews(self):
        self.setup_header("Interview Tracker")
        # NOTE: LabelStyle is now self.LabelStyle
        
        query = """
            SELECT 
                i.IntID, a.AppID, aps.Name AS Applicant, j.Title AS JobTitle, 
                i.Date, i.Result, a.Status
            FROM Interview i
            JOIN Application a ON i.AppID = a.AppID
            JOIN Applicant aps ON a.ApplicantID = aps.ApplicantID
            JOIN Job j ON a.JobID = j.JobID
        """
        params = []
        # Filter interviews based on RecruiterID (Role-based data filtering)
        if self.role == "recruiter" and self.linked_id:
             query += " JOIN Recruiter r ON j.RecruiterID = r.RecruiterID WHERE r.RecruiterID=%s"
             params = [self.linked_id]

        def fetch_action(cursor):
            cursor.execute(query, params)
            return cursor.fetchall()

        data = execute_db_operation(fetch_action, error_title="Interviews Load Error", use_dict_cursor=True)
        if not data: return

        cols = ("IntID", "AppID", "Applicant", "JobTitle", "Date", "Current Status", "Interview Result")
        tree = self._create_treeview(self.content_frame, cols)
        for row in data: 
            tree.insert("", tk.END, values=(
                row['IntID'], row['AppID'], row['Applicant'], row['JobTitle'], 
                row['Date'], row['Status'], row['Result']
            ))

        # Process Interview button visible only to admin/recruiter (Role-based access check)
        if self.role in ("admin", "recruiter"):
            def process_interview_result_modal():
                sel = tree.focus()
                if not sel: return CustomDialog.show_info(self.master, "Select Item", "Select an interview first.")
                int_id = tree.item(sel)["values"][0]
                app_id = tree.item(sel)["values"][1]
                
                # Use Toplevel from ttkbootstrap for themed appearance
                win = ttk.Toplevel(self.master, size=(400, 220), transient=self.master)
                win.title("Process Interview Result")
                
                # NOTE: FrameStyle, LabelStyle, ButtonStyle now accessible via self.
                frame = self.FrameStyle(win, padding=15)
                frame.pack(fill="both", expand=True)

                self.LabelStyle(frame, text=f"Interview ID: {int_id} (AppID: {app_id})", font=("Segoe UI", 12, "bold")).pack(pady=5)
                
                result_var = tk.StringVar(value="Pending")
                opts = ["Pending", "Selected", "Rejected"]
                opt = ttk.Combobox(frame, textvariable=result_var, values=opts, state="readonly", width=30)
                opt.pack(pady=5)
                
                def save():
                    new_result = result_var.get()
                    if new_result not in opts: return CustomDialog.show_info(self.master, "Invalid Result", "Please select a valid result.")
                    
                    def db_action(cursor):
                        cursor.callproc('ProcessInterviewResult', (int_id, new_result))
                        return True
                    
                    if execute_db_operation(db_action, error_title="Processing Failed"):
                        win.destroy()
                        self.run_with_loading(self.view_interviews)
                        CustomDialog.show_info(self.master, "Success", f"Interview {int_id} processed. Application status updated.")

                if HAS_BOOTSTRAP:
                    self.ButtonStyle(frame, text="Finalize Result", bootstyle="success", command=save, width=18).pack(pady=10)
                else:
                    self.ButtonStyle(frame, text="Finalize Result", bg="#27AE60", fg="white", command=save, width=18, relief='flat').pack(pady=10)

            btn_frame = self.FrameStyle(self.content_frame) # FIX: Use self.FrameStyle here
            btn_frame.pack(pady=15)
            
            if HAS_BOOTSTRAP:
                ttk.Button(btn_frame, text="✅ Process Interview", bootstyle="primary", command=process_interview_result_modal).pack(side=tk.LEFT, padx=10)
            else:
                tk.Button(btn_frame, text="✅ Process Interview", bg="#0A66C2", fg="white", relief='flat', command=process_interview_result_modal).pack(side=tk.LEFT, padx=10)


    # --- VIEW: My Profile (Applicant Only) ---
    def view_my_profile(self):
        # Role-based access check
        if self.role != 'applicant' or not self.linked_id: return
        self.setup_header("My Applicant Profile")
        
        # NOTE: Aliases used as self.FrameStyle, etc.
        
        def fetch_action(cursor):
            cursor.execute("SELECT Name, Email, Phone, Resume FROM Applicant WHERE ApplicantID=%s", (self.linked_id,))
            return cursor.fetchone()

        applicant_data = execute_db_operation(fetch_action, error_title="Profile Load Error", use_dict_cursor=True)
        if not applicant_data: return
        
        if not applicant_data:
            self.LabelStyle(self.content_frame, text="Profile not found.", bootstyle="danger" if HAS_BOOTSTRAP else None).pack(pady=50)
            return

        profile_card = self.FrameStyle(self.content_frame, padding=30, relief="flat", borderwidth=1, bootstyle="info" if HAS_BOOTSTRAP else None)
        profile_card.pack(pady=20, padx=20)
        
        fields = ["Name", "Email", "Phone", "Resume Path"]
        entries = {}
        for i, field in enumerate(fields):
            self.LabelStyle(profile_card, text=f"{field}:", font=("Segoe UI", 10, "bold")).grid(row=i, column=0, sticky='w', pady=5, padx=10)
            
            # Use TtkEntry
            entry = ttk.Entry(profile_card, width=40)
            entry.insert(0, str(applicant_data.get(field.split()[0].lower()) or ""))
            entry.grid(row=i, column=1, pady=5, padx=10)
            entries[field] = entry

        def choose_resume():
            path = filedialog.askopenfilename(title="Select New Resume File",
                                              filetypes=[("Documents", "*.pdf;*.docx"), ("All Files", "*.*")])
            if path:
                entries["Resume Path"].delete(0, tk.END)
                entries["Resume Path"].insert(0, os.path.relpath(path))

        if HAS_BOOTSTRAP:
            self.ButtonStyle(profile_card, text="Upload/Browse", command=choose_resume, bootstyle="secondary").grid(row=3, column=2, padx=10)
        else:
            self.ButtonStyle(profile_card, text="Upload/Browse", command=choose_resume, relief='flat', bg='lightgray').grid(row=3, column=2, padx=10)


        def save_profile():
            name = entries["Name"].get().strip()
            email = entries["Email"].get().strip()
            phone = entries["Phone"].get().strip()
            resume = entries["Resume Path"].get().strip()
            
            if not name or not email:
                return CustomDialog.show_info(self.master, "Input Required", "Name and Email are mandatory.")

            def update_action(cursor):
                cursor.execute("UPDATE Applicant SET Name=%s, Email=%s, Phone=%s, Resume=%s WHERE ApplicantID=%s",
                                 (name, email, phone, resume, self.linked_id))
                return True

            if execute_db_operation(update_action, error_title="Profile Update Failed"):
                CustomDialog.show_info(self.master, "Success", "Profile updated successfully!")
                self.run_with_loading(self.view_my_profile) # Reload view
        
        if HAS_BOOTSTRAP:
            self.ButtonStyle(profile_card, text="Save Changes", command=save_profile, bootstyle="success", width=15).grid(row=4, column=1, pady=20)
        else:
            self.ButtonStyle(profile_card, text="Save Changes", command=save_profile, bg="#27AE60", fg="white", width=15, relief='flat').grid(row=4, column=1, pady=20)


    # --- REPORTS (With PDF Export) ---
    def show_reports(self):
        self.setup_header("Reports & Insights")
        
        # NOTE: Aliases used as self.FrameStyle, etc.
        
        # Use ttk.Notebook
        notebook = ttk.Notebook(self.content_frame)
        notebook.pack(fill="both", expand=True, padx=10, pady=5)

        # PDF Export Button (Themed)
        if HAS_REPORTLAB:
            if HAS_BOOTSTRAP:
                self.ButtonStyle(self.content_frame, text="⬇️ Export Current Tab to PDF", command=lambda: self.export_to_pdf(notebook), bootstyle="warning").pack(pady=5)
            else:
                self.ButtonStyle(self.content_frame, text="⬇️ Export Current Tab to PDF", command=lambda: self.export_to_pdf(notebook), bg='#F39C12', fg='white', relief='flat').pack(pady=5)
        else:
            self.LabelStyle(self.content_frame, text="PDF Export is disabled (ReportLab library missing).", bootstyle="danger" if HAS_BOOTSTRAP else None).pack(pady=5)


        def create_report_tab(title, query, columns, notebook):
            frame = self.FrameStyle(notebook, padding=5) # FIX: Use self.FrameStyle
            notebook.add(frame, text=title)
            
            tree = self._create_treeview(frame, columns)

            def fetch_data(query):
                # FIX: Use new thread-safe connection wrapper for SELECTs
                def fetch_action(cursor):
                    cursor.execute(query)
                    return cursor.fetchall()
                
                # Execute the action without a commit, just fetch data
                conn = get_new_db_connection()
                if not conn: return []
                
                cursor = conn.cursor(dictionary=True, buffered=True)
                try:
                    cursor.execute(query)
                    data = cursor.fetchall()
                    return data
                except Exception as e:
                    # NOTE: Do NOT use messagebox here, as we are in a background thread without main loop access.
                    print(f"Report Query Error '{title}': {e}")
                    return []
                finally:
                    cursor.close()
                    conn.close()

            # Execute data fetching on load
            self.master.after(100, lambda: self._populate_report_tree(tree, fetch_data(query), frame))
            
            return tree

        # Report 1: Application Count Per Job (Uses GROUP BY)
        create_report_tab("App Count by Job", 
                          "SELECT j.Title, COUNT(a.AppID) AS TotalApplications FROM Job j LEFT JOIN Application a ON j.JobID = a.JobID GROUP BY j.Title ORDER BY TotalApplications DESC", 
                          ("Job Title", "Applications"), notebook)

        # Report 2: Job Posting Age (Uses SQL FUNCTION: GetJobPostingAge)
        create_report_tab("Job Age (Days)",
                          "SELECT Title, PostedDate, GetJobPostingAge(PostedDate) AS AgeInDays FROM Job ORDER BY AgeInDays DESC",
                          ("Job Title", "Posted Date", "Age in Days"), notebook)
        
        # Report 3: Recruiter Job Performance (Uses SQL VIEW: RecruiterJobStatistics)
        create_report_tab("Recruiter Stats",
                          "SELECT RecruiterName, CompanyName, Title, TotalApplications, HiredCount FROM RecruiterJobStatistics",
                          ("Recruiter", "Company", "Job", "Total Apps", "Hired Count"), notebook)
    
    def _populate_report_tree(self, tree, data, frame):
        for item in tree.get_children(): tree.delete(item)
        
        # NOTE: LabelStyle is now self.LabelStyle
        
        if not data:
            self.LabelStyle(frame, text="No data available for this report.", bootstyle="secondary" if HAS_BOOTSTRAP else None).pack(pady=20)
            return
            
        for row in data:
            values = tuple(row.values())
            tree.insert("", tk.END, values=values)

    def export_to_pdf(self, notebook):
        if not HAS_REPORTLAB: return messagebox.showerror("Error", "ReportLab library is required for PDF export.")
        
        current_tab_index = notebook.index(notebook.select())
        current_tab_name = notebook.tab(current_tab_index, "text")
        current_tab_widget = notebook.winfo_children()[current_tab_index]
        # Assuming the treeview is the first widget inside the report frame
        tree = current_tab_widget.winfo_children()[0].winfo_children()[0] 

        filename = filedialog.asksaveasfilename(defaultextension=".pdf",
                                                 filetypes=[("PDF files", "*.pdf")],
                                                 initialfile=f"{current_tab_name}_Report.pdf")
        if not filename: return

        c = pdf_canvas.Canvas(filename, pagesize=letter)
        width, height = letter

        # Title
        c.setFont("Helvetica-Bold", 16)
        c.drawString(30, height - 40, f"Job Tracker Report: {current_tab_name}")
        c.setFont("Helvetica", 10)
        c.drawString(30, height - 60, f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Table Headers
        columns = tree["columns"]
        data = [columns] + [tree.item(item)['values'] for item in tree.get_children()]

        # Draw Table (simple calculation)
        x, y = 30, height - 90
        row_height = 15
        col_widths = [(width - 60) / len(columns) for _ in columns]

        for row_data in data:
            for i, cell in enumerate(row_data):
                c.rect(x + sum(col_widths[:i]), y, col_widths[i], row_height)
                c.drawString(x + sum(col_widths[:i]) + 2, y + 4, str(cell)[:25]) # Truncate for space
            y -= row_height
            if y < 30: # Check for page break
                c.showPage()
                y = height - 30
                c.setFont("Helvetica", 10)
        
        c.save()
        messagebox.showinfo("Success", f"Report exported successfully to:\n{filename}")


# ---------- LAUNCH ----------
if __name__ == "__main__":
    
    # Use create_window function for themed application shell or fallback
    if HAS_BOOTSTRAP:
        root = create_window("cosmo") 
        # Safely set the style object if needed
        if not hasattr(root, 'style') or not root.style:
            try:
                root.style = Style(root)
            except:
                pass

    else:
        root = create_window(None)
        # Inform user about missing dependency only if not already done by messagebox at import
        if not HAS_BOOTSTRAP and "ttkbootstrap" not in sys.modules:
            messagebox.showwarning("Missing Dependency", "To enable the full professional UI (Dark Mode, Sleek Theme), please run: 'pip install ttkbootstrap'")

    
    if len(sys.argv) < 3:
        # Default to Admin mode for testing if launched directly
        print("Launching in default mode (Admin, UserID=1, LinkedID=1). Pass arguments (role, user_id, linked_id) to change.")
        app = JobTrackerApp(root, "admin", user_id=1, linked_id=1) 
    else:
        role = sys.argv[1]
        user_id = int(sys.argv[2])
        linked = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "0" else None
        app = JobTrackerApp(root, role, user_id, linked)
        
    root.mainloop()
