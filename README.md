# 📂 Threaded Virtual File System (Lab 12)

Welcome to the **Threaded Virtual File System** project. This system implements a simulated file system that supports concurrent operations using Python's threading capabilities. It handles file persistence, directory structures, and shared resource management with thread-safety.

---

## 🚀 1. System Requirements

*   **Python**: version 3.7 or higher
*   **Dependencies**: Zero external libraries. Uses only Python standard library:
    *   `threading` (Concurrency)
    *   `pickle` (Persistence)
    *   `os`, `sys`, `math`, `datetime`

---

## 🏗️ 2. File Structure

### 📥 Prerequisites
Before running, ensure your directory contains:
- `lab12.py` — The core program logic.
- `input_thread<k>.txt` — Command files for each thread (e.g., `input_thread1.txt`).
- `sample.dat` — (Optional) Pre-existing virtual disk state.

### 📤 Generated Files
After execution, the system generates/updates:
- `output_thread<k>.txt` — Detailed execution logs for each thread.
- `sample.dat` — The persisted virtual disk state.

---

## 🏃 3. How to Run

1. Open a terminal in the project directory.
2. Execute the following command:
   ```bash
   python lab12.py <k>
   ```
   *Replace `<k>` with the number of threads you want to launch.*

**Examples:**
- `python lab12.py 1` — Launches a single thread.
- `python lab12.py 3` — Launches three concurrent threads.

---

## 📜 4. Command Reference

Place these commands in your `input_thread<x>.txt` files (one per line).
*Note: Lines starting with `#` are ignored.*

| Command | Format | Description |
| :--- | :--- | :--- |
| **Create** | `create filename.txt` | Create a new empty file. |
| **Delete** | `delete filename.txt` | Delete a file or empty directory. |
| **Mkdir** | `mkdir dirname` | Create a new subdirectory. |
| **Chdir** | `chdir dirname` | Change directory (`..` for up, `/` for root). |
| **Move** | `move source,target` | Rename or move a file. |
| **Open** | `open filename,mode` | Open a file (`r` for read, `w` for write). |
| **Close** | `close filename` | Close an open file. |
| **Write** | `write_to_file filename,text` | Append text to an open file. |
| **Read** | `read_from_file filename` | Read entire content of a file. |
| **Truncate**| `truncate_file filename,size`| Truncate file to specific byte size. |
| **Map** | `show_memory_map` | Display block usage and directory tree. |

---

## 📂 5. Directory Structure

The system uses a hierarchical tree structure:
```text
/                          ← root
├── alpha.txt              ← file at root level
├── gamma.txt              ← file at root level
├── logs/                  ← subdirectory
└── subdir/                ← subdirectory
    └── beta.txt           ← file inside subdir
```
> [!TIP]
> **Independent Navigation**: Each thread maintains its own independent current working directory. Thread 1 can navigate to `/logs` while Thread 2 stays in `/root`.

---

## 📝 6. Understanding Output Files

Every command logs exactly one line to its respective output file:
- ✅ `[OK]` — Command executed successfully.
- ❌ `[ERROR]` — Command failed (includes reason).

**Example Output:**
```text
[OK] create alpha.txt
[OK] open alpha.txt (w)
[OK] write_to_file alpha.txt
[ERROR] 'beta.txt' is not open.
```

---

## 💾 7. Persistence Behaviour

The system state is saved in `sample.dat` using Python's **pickle** serialization.
- **Saved Data**: Full directory tree, raw file bytes, and free block pool.
- **Persistence**: State is loaded at startup and saved once all threads complete.
- **Reset**: To start fresh, simply delete `sample.dat`.

---

## 🛠️ 8. Common Errors & Solutions

| Error Message | Cause | Solution |
| :--- | :--- | :--- |
| `input_threadX.txt not found` | Input file missing. | Create the file before running. |
| `'x' already exists` | Duplicate naming. | Use a unique name or delete existing. |
| `'x' is not open` | Accessing closed file. | Call `open` before reading/writing. |
| `Directory 'x' not found` | Invalid `chdir` path. | Ensure the directory exists first. |
| `Disk full` | All 1024 blocks used. | Delete files to free space. |

---
*Created for OS Lab 12 — DANYAL AQEEL*
