# Job Application Tracker

A desktop job application tracking system built with Python, Tkinter, ttkbootstrap, ReportLab, and MySQL.

## Project Structure

- `JOBapplicationtracker/` - Python GUI application source code.
- `phase1/` - Phase 1 database design and project documents.
- `phase2/` - Phase 2 SQL, presentation, ER diagram, and case study documents.

## Setup

1. Install the Python dependencies:

   ```powershell
   pip install -r .\JOBapplicationtracker\requirements.txt
   ```

2. Set the MySQL password in your environment:

   ```powershell
   $env:DB_PASSWORD="your_mysql_password"
   ```

3. Run the app:

   ```powershell
   python .\JOBapplicationtracker\login_gui.py
   ```

Optional database environment variables:

- `DB_HOST` defaults to `localhost`
- `DB_USER` defaults to `root`
- `DB_NAME` defaults to `JobApplicationDB`
