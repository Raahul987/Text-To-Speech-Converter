import pyttsx3
import os
import re
import pandas as pd
import asyncio
import edge_tts
from tkinter import Tk, Label, Button, Text, Entry, filedialog, END, Frame, Radiobutton, IntVar, messagebox
from PIL import Image, ImageTk
import sys


# ---------------- Base Path Setup ----------------
BASE_PATH = None
if getattr(sys, 'frozen', False):
    BASE_PATH = sys._MEIPASS
else:
    BASE_PATH = os.getcwd()


# ---------------- Sanitizers ----------------
def sanitize_filename(text):
    text = text.strip()
    if not text:
        return None
    filename = re.sub(r'\s+', ' ', text).strip()
    filename = filename[:80]
    return filename if filename else None


def sanitize_speech(text):
    text = text.strip()
    if not text:
        return None

    # Skip purely numeric or mostly numeric text
    if re.fullmatch(r'\d+(\.\d+)?', text) or len(re.findall(r'\d', text)) > len(text) / 2:
        return None

    # Expand common titles
    text = re.sub(r'\bDr\b\.?', 'Doctor', text, flags=re.IGNORECASE)
    text = re.sub(r'\bMr\b\.?', 'Mister', text, flags=re.IGNORECASE)
    text = re.sub(r'\bMiss\b\.?', 'Miss', text, flags=re.IGNORECASE)
    text = re.sub(r'\bMrs\b\.?', 'Mistress', text, flags=re.IGNORECASE)

    # Remove unwanted special characters
    clean_text = re.sub(r'[^A-Za-z\s\u0B80-\u0BFF]', '', text)  # ✅ Allow Tamil characters
    clean_text = re.sub(r'\s+', ' ', clean_text).strip()

    # Allow single alphabets or short words
    if len(clean_text) < 3:
        if re.fullmatch(r'[A-Za-z\u0B80-\u0BFF]', clean_text):
            return clean_text
        elif len(clean_text.split()) == 1 and len(clean_text) >= 1:
            return clean_text
        else:
            return None

    return clean_text if clean_text else None


# ---------------- Tamil Detection ----------------
def is_tamil(text):
    """Detect Tamil text based on Unicode range."""
    return any('\u0B80' <= ch <= '\u0BFF' for ch in text)


# ---------------- Tamil TTS ----------------
async def tamil_tts(text, output_path):
    """Convert Tamil text to speech using edge_tts."""
    voice = "ta-IN-PallaviNeural"  # Clear and natural Tamil female voice
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)


# ---------------- Browsing ----------------
def browse_excel_file():
    file = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
    if file:
        excel_entry.delete(0, END)
        excel_entry.insert(0, file)


def browse_output_folder():
    folder = filedialog.askdirectory()
    if folder:
        output_entry.delete(0, END)
        output_entry.insert(0, folder)


# ---------------- Cell Range Parser ----------------
def parse_cell_range(range_str):
    match = re.match(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", range_str.strip(), re.I)
    if not match:
        return None
    start_col, start_row, end_col, end_row = match.groups()
    start_col_idx = col_to_index(start_col.upper())
    end_col_idx = col_to_index(end_col.upper())
    return int(start_row) - 1, start_col_idx, int(end_row) - 1, end_col_idx


def col_to_index(col):
    idx = 0
    for char in col:
        idx = idx * 26 + (ord(char.upper()) - ord('A')) + 1
    return idx - 1


# ---------------- Conversion ----------------
def convert_to_speech():
    output_folder = output_entry.get().strip()
    if not output_folder:
        status_label.config(text="⚠ Please select output folder!", fg="red")
        return

    try:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        for v in voices:
            if "female" in v.name.lower() or "zira" in v.name.lower():
                engine.setProperty("voice", v.id)
                break
        engine.setProperty("rate", 175)

        saved_files = []

        async def process_tamil_tasks(tasks):
            """Run Tamil TTS tasks asynchronously."""
            if tasks:
                await asyncio.gather(*tasks)

        tamil_tasks = []  # Store Tamil lines for async processing

        if input_mode.get() == 1:  # Excel mode
            excel_file = excel_entry.get().strip()
            if not excel_file or not os.path.isfile(excel_file):
                status_label.config(text="⚠ Please select a valid Excel file!", fg="red")
                return

            df = pd.read_excel(excel_file, header=None)
            if df.empty:
                status_label.config(text="⚠ Excel file is empty!", fg="red")
                return

            range_str = cell_range_entry.get().strip()
            if range_str:
                parsed = parse_cell_range(range_str)
                if parsed:
                    start_row, start_col, end_row, end_col = parsed
                    df = df.iloc[start_row:end_row + 1, start_col:end_col + 1]
                else:
                    messagebox.showwarning("⚠ Invalid Range", "Invalid cell range format. Example: A1:A10")
                    return

            base_name = os.path.splitext(os.path.basename(excel_file))[0]
            sub_output_folder = os.path.join(output_folder, base_name)
            os.makedirs(sub_output_folder, exist_ok=True)

            for r in range(df.shape[0]):
                for c in range(df.shape[1]):
                    cell_value = str(df.iat[r, c]).strip()
                    if not cell_value or cell_value.lower() in ["nan", "none"]:
                        continue

                    filename = sanitize_filename(cell_value)
                    speech_line = sanitize_speech(cell_value)
                    if not (filename and speech_line):
                        continue

                    output_path = os.path.join(sub_output_folder, f"{filename}.wav")

                    if is_tamil(speech_line):
                        tamil_tasks.append(tamil_tts(speech_line, output_path))
                    else:
                        engine.save_to_file(speech_line, output_path)

                    saved_files.append(f"{filename}.wav")

        else:  # Text mode
            text = text_box.get("1.0", END).strip()
            if not text:
                status_label.config(text="⚠ Please enter some text!", fg="red")
                return

            base_name = "TextInput"
            sub_output_folder = os.path.join(output_folder, base_name)
            os.makedirs(sub_output_folder, exist_ok=True)

            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                filename = sanitize_filename(line)
                speech_line = sanitize_speech(line)
                if not (filename and speech_line):
                    continue

                output_path = os.path.join(sub_output_folder, f"{filename}.wav")

                if is_tamil(speech_line):
                    tamil_tasks.append(tamil_tts(speech_line, output_path))
                else:
                    engine.save_to_file(speech_line, output_path)

                saved_files.append(f"{filename}.wav")

        # Run English tasks
        engine.runAndWait()

        # Run Tamil async tasks
        if tamil_tasks:
            asyncio.run(process_tamil_tasks(tamil_tasks))

        if saved_files:
            messagebox.showinfo("✅ Success",
                                f"Conversion Completed!\n\nSaved {len(saved_files)} file(s) in:\n{sub_output_folder}")
            status_label.config(text=f"✅ {len(saved_files)} file(s) created successfully!", fg="green")
        else:
            status_label.config(text="⚠ No valid input to convert!", fg="red")

    except Exception as e:
        status_label.config(text=f"❌ Error: {e}", fg="red")


# ---------------- Reset ----------------
def reset_fields():
    text_box.delete("1.0", END)
    excel_entry.delete(0, END)
    output_entry.delete(0, END)
    cell_range_entry.delete(0, END)
    status_label.config(text="")


# ---------------- Mode Switch ----------------
def switch_mode():
    for widget in input_container.winfo_children():
        widget.pack_forget()
    if input_mode.get() == 1:
        excel_frame.pack(fill="x", pady=(5, 10))
        cell_range_frame.pack(fill="x", pady=(0, 10))
    else:
        text_frame.pack(fill="x", pady=(5, 10))


# ---------------- UI ----------------
root = Tk()
root.title("Speech Converter (English + Tamil)")
root.geometry("480x680")
root.configure(bg="#e8eefe")

frame = Frame(root, bg="white", bd=2)
frame.place(relx=0.5, rely=0.5, anchor="center", width=450, height=650)

Label(frame, text="Speech Converter (English + Tamil)", font=("Arial", 16, "bold"), fg="black", bg="white").pack(pady=15)

# Mode selection
input_mode = IntVar(value=1)
Label(frame, text="Select Input Mode:", font=("Arial", 10, "bold"), bg="white").pack(anchor="w", padx=20, pady=(5, 0))
Radiobutton(frame, text="Excel File", variable=input_mode, value=1, command=switch_mode, bg="white").pack(anchor="w", padx=40)
Radiobutton(frame, text="Enter Text", variable=input_mode, value=2, command=switch_mode, bg="white").pack(anchor="w", padx=40)

# Input container
input_container = Frame(frame, bg="white")
input_container.pack(fill="x", padx=20, pady=(10, 0))

# Excel input
excel_frame = Frame(input_container, bg="white")
Label(excel_frame, text="Select Excel File:", font=("Arial", 10, "bold"), bg="white").pack(anchor="w", pady=(5, 0))
excel_entry = Entry(excel_frame, width=28, font=("Arial", 10))
excel_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
Button(excel_frame, text="Browse", command=browse_excel_file, bg="#6c63ff", fg="white").pack(side="right")

# Cell range input
cell_range_frame = Frame(input_container, bg="white")
Label(cell_range_frame, text="Cell Range (optional):", font=("Arial", 10, "bold"), bg="white").pack(anchor="w", pady=(5, 0))
cell_range_entry = Entry(cell_range_frame, width=30, font=("Arial", 10))
cell_range_entry.pack(fill="x", padx=(0, 5), pady=(0, 3))
Label(cell_range_frame, text="Example: A1:A10 (leave empty to read all)", font=("Arial", 8, "italic"), bg="white", fg="gray").pack(anchor="w")

# Text input
text_frame = Frame(input_container, bg="white")
Label(text_frame, text="Enter Text:", font=("Arial", 10, "bold"), bg="white").pack(anchor="w", pady=(5, 0))
text_box = Text(text_frame, height=6, width=44, wrap="word", font=("Arial", 10))
text_box.pack(pady=5)

# Default view
excel_frame.pack(fill="x", pady=(5, 10))
cell_range_frame.pack(fill="x", pady=(0, 10))

# Output folder
Label(frame, text="Select Output Folder:", font=("Arial", 10, "bold"), bg="white").pack(anchor="w", padx=20, pady=(10, 0))
folder_frame = Frame(frame, bg="white")
folder_frame.pack(padx=20, pady=5, fill="x")
output_entry = Entry(folder_frame, width=28, font=("Arial", 10))
output_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
Button(folder_frame, text="Browse", command=browse_output_folder, bg="#6c63ff", fg="white").pack(side="right")

# Buttons
Button(frame, text="START CONVERSION", command=convert_to_speech,
       bg="green", fg="white", font=("Arial", 10, "bold"), width=20).pack(pady=15)
Button(frame, text="RESET", command=reset_fields,
       bg="red", fg="white", font=("Arial", 10, "bold"), width=20).pack()

# Status label
status_label = Label(frame, text="", font=("Arial", 9, "bold"), bg="white", justify="center")
status_label.pack(pady=15)


# ---------------- Footer (bottom-right logo) ----------------
footer_frame = Frame(frame, bg="white")
footer_frame.place(relx=1.0, rely=1.0, anchor="se", x=-10, y=-10)
Label(footer_frame, text="Created by ", font=("Arial", 9, "italic"), bg="white").pack(side="left")

try:
    logo_path = r"D:\GSK\icons\Logo New Copy.png"
    exe_dir = os.path.dirname(sys.executable)
    exe_logo = os.path.join(exe_dir, "Logo New Copy.png")
    if os.path.exists(exe_logo):
        logo_path = exe_logo
    elif getattr(sys, 'frozen', False):
        bundled_path = os.path.join(sys._MEIPASS, "Logo New Copy.png")
        if os.path.exists(bundled_path):
            logo_path = bundled_path

    logo_img = Image.open(logo_path)
    logo_img = logo_img.resize((60, 25))
    logo_photo = ImageTk.PhotoImage(logo_img)
    logo_label = Label(footer_frame, image=logo_photo, bg="white")
    logo_label.image = logo_photo
    logo_label.pack(side="left", padx=(6, 0))

except Exception:
    Label(footer_frame, text="[Logo not found]", font=("Arial", 9), fg="red", bg="white").pack(side="left")


root.mainloop()
