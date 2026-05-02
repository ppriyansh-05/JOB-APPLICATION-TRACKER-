import tkinter as tk
from tkinter import messagebox, ttk
import mysql.connector
import subprocess
import os, sys

# ---------------- Modern Theme Colors & Fonts ----------------
# New background color for subtle gradient feel
BG = "#EDF2F9"              
CARD = "#FFFFFF"            
PRIMARY = "#0A66C2"         
HOVER_PRIMARY = "#004B8F"   
TEXT = "#1F2937"            
MUTED = "#6B7280"           
DANGER = "#DC3545"          
HOVER_DANGER = "#A71D3A"    
SHADOW_COLOR = "#CCD5E0" # Subtle gray shadow color
WHITE = "#FFFFFF"        # Explicitly define WHITE here for use in function below

FONT_TITLE = ("Segoe UI", 18, "bold") # Slightly larger title
FONT_HEADING = ("Segoe UI", 11, "bold")
FONT_BODY = ("Segoe UI", 11)
FONT_HELP = ("Segoe UI", 8)

# -------------------- BUTTON SHADOW FUNCTION --------------------
# Placed here to ensure it can access all global color/font constants
def create_shadow_button(parent, text, command, bg_color, active_color, shadow_color):
    """Creates a button with a 3D shadow effect using a wrapper Frame."""
    # 1. Shadow Frame (simulates shadow/depth)
    shadow_frame = tk.Frame(parent, bg=shadow_color, bd=0)
    
    # 2. Button (placed inside shadow frame, slightly offset)
    # The fix: WHITE is now definitely defined globally before this line is executed.
    btn = tk.Button(shadow_frame, text=text, bg=bg_color, fg=WHITE, font=FONT_HEADING,
                    activebackground=active_color, activeforeground=WHITE, 
                    relief="flat", width=16, height=1, command=command,
                    padx=5, pady=5)
    
    # Adjust position slightly to reveal the 'shadow' below and to the right
    btn.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0, x=-2, y=-2)
    
    # Simple lift/depress effect on click/release for realism
    def depress(e): btn.place(x=-1, y=-1)
    def lift(e): btn.place(x=-2, y=-2)
    
    btn.bind("<ButtonPress-1>", depress)
    btn.bind("<ButtonRelease-1>", lift)
    
    return shadow_frame

# -------------------- Database Connection --------------------
DB_HOST = "localhost"
DB_USER = "root"
DB_PASS = os.getenv("DB_PASSWORD", "")
DB_NAME = "JobApplicationDB"

def connect_db():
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
        messagebox.showerror("DB Connection Error", f"Could not connect to database:\n{e}")
        return None

# -------------------- Login Function --------------------
def login_user(event=None):
    username = ent_user.get().strip()
    password = ent_pass.get().strip()

    if not username or not password:
        messagebox.showwarning("Missing", "Please enter both username and password.")
        return

    db = connect_db()
    if not db:
        return

    try:
        cur = db.cursor(dictionary=True)
        sql = """SELECT UserID, Username, Role, LinkedRecruiterID, LinkedApplicantID
                 FROM `User` WHERE Username=%s AND PasswordHash=%s"""
        cur.execute(sql, (username, password))
        user = cur.fetchone()
        cur.close()
        db.close()

        if not user:
            messagebox.showerror("Login Failed", "Invalid username or password.")
            return

        messagebox.showinfo("Welcome", f"Hello, {user['Username']} — logging you in.")
        root.destroy()

        linked_id = user.get("LinkedRecruiterID") or user.get("LinkedApplicantID") or 0

        main_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main_gui.py")
        subprocess.Popen([sys.executable, main_path, user["Role"], str(user["UserID"]), str(linked_id)])
    except mysql.connector.Error as e:
        messagebox.showerror("Database Error", str(e))


# ------------------ UI Build ------------------
root = tk.Tk()
root.title("Job Application Tracker — Login")
root.geometry("520x380")
root.configure(bg=BG)
root.resizable(False, False)

# center window
root.update_idletasks()
w = root.winfo_screenwidth(); h = root.winfo_screenheight()
size = tuple(int(_) for _ in root.geometry().split('+')[0].split('x'))
root.geometry(f"+{int((w-size[0])/2)}+{int((h-size[1])/2)}")

# Card frame with simulated shadow (using relief and highlight)
card = tk.Frame(root, bg=CARD, bd=0, relief="flat", highlightbackground=SHADOW_COLOR, highlightcolor=SHADOW_COLOR, highlightthickness=3)
card.place(relx=0.5, rely=0.5, anchor="center", width=420, height=330)

# Header
lbl_title = tk.Label(card, text="JOB APPLICATION TRACKER", bg=CARD, fg=PRIMARY, font=FONT_TITLE)
lbl_title.pack(pady=(18, 6))
lbl_sub = tk.Label(card, text="Secure Sign In", bg=CARD, fg=MUTED, font=("Segoe UI", 10))
lbl_sub.pack(pady=(0, 18))

# Username
frm_user = tk.Frame(card, bg=CARD)
frm_user.pack(fill="x", padx=28, pady=(4, 6))
tk.Label(frm_user, text="USERNAME", bg=CARD, fg=TEXT, anchor="w", font=FONT_HELP).pack(anchor="w")
# Entry field with focus effect
ent_user = ttk.Entry(frm_user, font=FONT_BODY, style='TEntry')
ent_user.pack(fill="x", pady=4)

# Password
frm_pass = tk.Frame(card, bg=CARD)
frm_pass.pack(fill="x", padx=28, pady=(4, 6))
tk.Label(frm_pass, text="PASSWORD", bg=CARD, fg=TEXT, anchor="w", font=FONT_HELP).pack(anchor="w")
# Entry field with focus effect
ent_pass = ttk.Entry(frm_pass, font=FONT_BODY, show="•", style='TEntry')
ent_pass.pack(fill="x", pady=4)


# --- Custom TTK Style for Entry Focus ---
style = ttk.Style()
style.theme_use('clam')
# Set a distinct focus color for entries
style.configure("TEntry", fieldbackground=CARD, bordercolor=MUTED)
style.map("TEntry", bordercolor=[('focus', PRIMARY)])


# --- Button Frame ---
btn_frame = tk.Frame(card, bg=CARD)
btn_frame.pack(pady=(15, 6))

# Log In Button with 3D Shadow
login_shadow_frame = create_shadow_button(
    btn_frame, 
    "LOG IN", 
    login_user, 
    PRIMARY, 
    HOVER_PRIMARY, 
    SHADOW_COLOR
)
login_shadow_frame.configure(width=165, height=40)
login_shadow_frame.grid(row=0, column=0, padx=8, pady=0)


# Exit Button with 3D Shadow
exit_shadow_frame = create_shadow_button(
    btn_frame, 
    "EXIT", 
    root.quit, 
    DANGER, 
    HOVER_DANGER, 
    SHADOW_COLOR
)
exit_shadow_frame.configure(width=165, height=40)
exit_shadow_frame.grid(row=0, column=1, padx=8, pady=0)


# Footer / helper text
lbl_help = tk.Label(root, text="Use demo users in 'User' table (admin/recruiter/applicant).", bg=BG, fg=MUTED, font=FONT_HELP)
lbl_help.pack(side="bottom", pady=5)

# Bind Enter key to login
root.bind("<Return>", login_user)

# focus on username
ent_user.focus_set()

root.mainloop()
