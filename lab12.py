import os
import math
import pickle
import sys
import threading
from datetime import datetime

# ─── Block Configuration ────────────────────────────────────────────────────
BLOCK_SIZE    = 64
TOTAL_BLOCKS  = 1024   # 64 KB virtual disk

# ─── FileObject ─────────────────────────────────────────────────────────────
class FileObject:
    """
    Returned by FileSystem.Open().
    Holds a cursor and a reference to the file's metadata node.
    All reads/writes go through this object.
    
    LAB 11 → LAB 12 CHANGE:
    - fout parameter added so the object writes to the thread's output file
      instead of calling print() or Console methods.
    """

    def __init__(self, fs, node, filepath, mode, fout):
        self.fs       = fs
        self.node     = node
        self.filepath = filepath
        self.mode     = mode
        self.cursor   = 0 if mode == 'r' else node['size']
        self.is_open  = True
        self.fout     = fout
        self.node['accessed_at'] = datetime.now()

    # ── internal helper ─────────────────────────────────────────────────────
    def _ensure_blocks(self, required_size):
        """Allocate additional blocks if the file needs to grow."""
        required_blocks = math.ceil(required_size / BLOCK_SIZE)
        while len(self.node['blocks']) < required_blocks:
            new_block = self.fs._allocate_block()   # lock already held by caller
            self.node['blocks'].append(new_block)

    # ── write ────────────────────────────────────────────────────────────────
    def Write_to_file(self, text, write_at=None):
        """
        LAB 11 → LAB 12:
        Logic identical to Lab 11.
        Lock is acquired by the caller (thread_worker) before this is called.
        Output redirected to fout instead of Console.
        """
        if not self.is_open:
            self.fout.write("[ERROR] File is closed.\n")
            return

        data       = text.encode('utf-8')
        start_pos  = self.node['size'] if write_at is None else write_at
        req_size   = max(self.node['size'], start_pos + len(data))

        self._ensure_blocks(req_size)

        self.node['size']        = req_size
        self.node['modified_at'] = datetime.now()

        bytes_written = 0
        while bytes_written < len(data):
            logical_pos    = start_pos + bytes_written
            block_index    = logical_pos  // BLOCK_SIZE
            block_offset   = logical_pos  %  BLOCK_SIZE
            physical_block = self.node['blocks'][block_index]
            chunk_size     = min(BLOCK_SIZE - block_offset,
                                 len(data)  - bytes_written)
            physical_addr  = (physical_block * BLOCK_SIZE) + block_offset

            self.fs.disk[physical_addr : physical_addr + chunk_size] = \
                data[bytes_written : bytes_written + chunk_size]

            bytes_written += chunk_size

        self.fout.write(f"[OK] write_to_file {self.filepath}\n")

    # ── read ─────────────────────────────────────────────────────────────────
    def Read_from_file(self, start=0, size=None):
        """
        LAB 11 → LAB 12:
        Logic identical to Lab 11.
        Output redirected to fout.
        """
        if not self.is_open:
            self.fout.write("[ERROR] File is closed.\n")
            return ""

        self.node['accessed_at'] = datetime.now()

        if size is None:
            size = self.node['size'] - start
        size = min(size, self.node['size'] - start)
        if size <= 0:
            self.fout.write("[OK] read_from_file (empty)\n")
            return ""

        data        = bytearray()
        bytes_read  = 0
        while bytes_read < size:
            logical_pos    = start + bytes_read
            block_index    = logical_pos  // BLOCK_SIZE
            block_offset   = logical_pos  %  BLOCK_SIZE
            physical_block = self.node['blocks'][block_index]
            chunk_size     = min(BLOCK_SIZE - block_offset, size - bytes_read)
            physical_addr  = (physical_block * BLOCK_SIZE) + block_offset

            data.extend(
                self.fs.disk[physical_addr : physical_addr + chunk_size]
            )
            bytes_read += chunk_size

        result = data.decode('utf-8', errors='replace')
        self.fout.write(f"[OK] read_from_file {self.filepath}: {result}\n")
        return result

    # ── truncate ─────────────────────────────────────────────────────────────
    def Truncate_file(self, max_size):
        """
        LAB 11 → LAB 12:
        Logic identical. Lock held by caller. Output to fout.
        """
        if not self.is_open:
            self.fout.write("[ERROR] File is closed.\n")
            return

        if max_size >= self.node['size']:
            self.fout.write("[OK] truncate_file (no change needed)\n")
            return

        required_blocks = math.ceil(max_size / BLOCK_SIZE)
        released = self.node['blocks'][required_blocks:]
        for b in released:
            self.fs.free_blocks.add(b)

        self.node['blocks']      = self.node['blocks'][:required_blocks]
        self.node['size']        = max_size
        self.node['modified_at'] = datetime.now()
        self.fout.write(f"[OK] truncate_file {self.filepath} → {max_size} bytes\n")


# ─── FileSystem ──────────────────────────────────────────────────────────────
class FileSystem:
    """
    LAB 11 → LAB 12 CHANGES SUMMARY:
    1. Added self.lock  — one mutex protects all shared state.
    2. Removed self.current_path — moved to per-thread local variable.
    3. Removed self.open_files  — moved to per-thread local dict.
    4. Every method now accepts current_path and fout as parameters
       instead of using global state and print().
    5. _save_disk() called once after all threads finish, not on every close.
    """

    def __init__(self):
        self.disk        = bytearray(BLOCK_SIZE * TOTAL_BLOCKS)
        self.free_blocks = set(range(TOTAL_BLOCKS))
        self.root        = {
            'type'       : 'dir',
            'contents'   : {},
            'created_at' : datetime.now()
        }
        self.lock = threading.Lock()   # ← NEW in Lab 12
        self._load_disk()

    # ── persistence ──────────────────────────────────────────────────────────
    def _save_disk(self):
        with open('sample.dat', 'wb') as f:
            pickle.dump((self.root, self.free_blocks, self.disk), f)

    def _load_disk(self):
        if os.path.exists('sample.dat'):
            try:
                with open('sample.dat', 'rb') as f:
                    self.root, self.free_blocks, self.disk = pickle.load(f)
            except Exception:
                pass   # corrupt or incompatible file — start fresh

    # ── internal helpers ─────────────────────────────────────────────────────
    def _allocate_block(self):
        """Caller must hold self.lock."""
        if not self.free_blocks:
            raise Exception("Disk full.")
        return self.free_blocks.pop()

    def _get_pwd_node(self, current_path):
        """
        LAB 11 → LAB 12:
        Now receives current_path as a parameter instead of
        reading self.current_path (which no longer exists).
        """
        node = self.root
        for part in current_path:
            node = node['contents'][part]
        return node

    # ── directory operations ─────────────────────────────────────────────────
    def Create(self, fName, current_path, fout):
        with self.lock:
            pwd = self._get_pwd_node(current_path)
            if fName in pwd['contents']:
                fout.write(f"[ERROR] '{fName}' already exists.\n")
                return
            pwd['contents'][fName] = {
                'type'       : 'file',
                'size'       : 0,
                'blocks'     : [],
                'created_at' : datetime.now(),
                'modified_at': datetime.now(),
                'accessed_at': datetime.now()
            }
            fout.write(f"[OK] create {fName}\n")

    def Delete(self, fName, current_path, fout):
        with self.lock:
            pwd = self._get_pwd_node(current_path)
            if fName not in pwd['contents']:
                fout.write(f"[ERROR] '{fName}' not found.\n")
                return
            node = pwd['contents'][fName]
            if node['type'] == 'dir' and node['contents']:
                fout.write(f"[ERROR] Directory '{fName}' is not empty.\n")
                return
            if node['type'] == 'file':
                for b in node['blocks']:
                    self.free_blocks.add(b)
            del pwd['contents'][fName]
            fout.write(f"[OK] delete {fName}\n")

    def Mkdir(self, dirName, current_path, fout):
        with self.lock:
            pwd = self._get_pwd_node(current_path)
            if dirName in pwd['contents']:
                fout.write(f"[ERROR] '{dirName}' already exists.\n")
                return
            pwd['contents'][dirName] = {
                'type'      : 'dir',
                'contents'  : {},
                'created_at': datetime.now()
            }
            fout.write(f"[OK] mkdir {dirName}\n")

    def chDir(self, dirName, current_path, fout):
        """
        LAB 11 → LAB 12:
        Modifies the caller's current_path list in place.
        Does NOT touch any shared state — no lock needed.
        """
        if dirName == '..':
            if current_path:
                current_path.pop()
            fout.write(f"[OK] chdir ..\n")
        elif dirName == '/':
            current_path.clear()
            fout.write(f"[OK] chdir /\n")
        else:
            with self.lock:
                pwd = self._get_pwd_node(current_path)
                if (dirName in pwd['contents'] and
                        pwd['contents'][dirName]['type'] == 'dir'):
                    current_path.append(dirName)
                    fout.write(f"[OK] chdir {dirName}\n")
                else:
                    fout.write(f"[ERROR] Directory '{dirName}' not found.\n")

    def Move(self, source, target, current_path, fout):
        with self.lock:
            pwd = self._get_pwd_node(current_path)
            if source not in pwd['contents']:
                fout.write(f"[ERROR] '{source}' not found.\n")
                return
            pwd['contents'][target] = pwd['contents'].pop(source)
            fout.write(f"[OK] move {source} → {target}\n")

    def Open(self, fName, mode, current_path, open_files, fout):
        with self.lock:
            pwd = self._get_pwd_node(current_path)
            if (fName not in pwd['contents'] or
                    pwd['contents'][fName]['type'] != 'file'):
                fout.write(f"[ERROR] '{fName}' not found.\n")
                return None
            file_obj = FileObject(
                self, pwd['contents'][fName], fName, mode, fout
            )
            open_files[fName] = file_obj
            fout.write(f"[OK] open {fName} ({mode})\n")
            return file_obj

    def Close(self, fName, open_files, fout):
        """
        LAB 11 → LAB 12:
        Does NOT call _save_disk() here anymore.
        Saving happens once after all threads complete.
        """
        if fName in open_files:
            open_files[fName].is_open = False
            del open_files[fName]
            fout.write(f"[OK] close {fName}\n")
        else:
            fout.write(f"[ERROR] '{fName}' is not open.\n")

    def show_memory_map(self, fout):
        with self.lock:
            used      = TOTAL_BLOCKS - len(self.free_blocks)
            usage_pct = (used / TOTAL_BLOCKS) * 100
            fout.write("Memory Map:\n")
            fout.write(f"Usage: {used}/{TOTAL_BLOCKS} blocks "
                       f"({usage_pct:.1f}%)\n")
            fout.write("Address | Size | Name\n")
            fout.write("-" * 30 + "\n")

            def walk(node, path="//"):
                meta_size = 64
                fout.write(f"{'N/A':<8}| {meta_size:<5}| {path} (metadata)\n")
                for name, child in node['contents'].items():
                    child_path = path + name
                    if child['type'] == 'file':
                        fout.write(
                            f"{'N/A':<8}| {child['size']:<5}| {child_path}\n"
                        )
                    else:
                        walk(child, child_path + "/")

            walk(self.root)


# ─── Thread Worker ───────────────────────────────────────────────────────────
def thread_worker(thread_id, fs):
    """
    LAB 11 → LAB 12:
    This function REPLACES the entire CLI while-loop from Lab 11.
    
    Each thread:
      - Opens its own input and output files.
      - Maintains its own current_path and open_files (NOT shared).
      - Reads one command per line and dispatches it.
      - Acquires fs.lock (inside each fs method) before touching shared state.
    """
    input_file  = f"input_thread{thread_id}.txt"
    output_file = f"output_thread{thread_id}.txt"

    # Per-thread state — completely independent per thread
    current_path = []
    open_files   = {}

    if not os.path.exists(input_file):
        with open(output_file, 'w') as fout:
            fout.write(f"[ERROR] {input_file} not found.\n")
        return

    with open(input_file, 'r') as fin, open(output_file, 'w') as fout:
        fout.write(f"=== Thread {thread_id} Output ===\n\n")

        for raw_line in fin:
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue   # skip blank lines and comments

            # ── parse command and arguments ──────────────────────────────
            # Split on first space only so arguments can contain spaces
            parts  = line.split(',')
            first  = parts[0].strip().split()
            action = first[0].lower()
            # Remaining tokens after the command keyword
            inline = first[1:]

            try:
                # ── CREATE ───────────────────────────────────────────────
                if action == 'create':
                    fname = inline[0] if inline else parts[1].strip()
                    fs.Create(fname, current_path, fout)

                # ── DELETE ───────────────────────────────────────────────
                elif action == 'delete':
                    fname = inline[0] if inline else parts[1].strip()
                    fs.Delete(fname, current_path, fout)

                # ── MKDIR ────────────────────────────────────────────────
                elif action == 'mkdir':
                    dname = inline[0] if inline else parts[1].strip()
                    fs.Mkdir(dname, current_path, fout)

                # ── CHDIR ────────────────────────────────────────────────
                elif action in ('chdir', 'cd'):
                    dname = inline[0] if inline else parts[1].strip()
                    fs.chDir(dname, current_path, fout)

                # ── MOVE ─────────────────────────────────────────────────
                elif action == 'move':
                    src = inline[0] if inline else parts[1].strip()
                    tgt = parts[1].strip() if not inline else parts[1].strip()
                    fs.Move(src, tgt, current_path, fout)

                # ── OPEN ─────────────────────────────────────────────────
                elif action == 'open':
                    # format: open filename,mode
                    fname = inline[0] if inline else parts[0].split()[1]
                    mode  = parts[1].strip() if len(parts) > 1 else 'r'
                    fs.Open(fname, mode, current_path, open_files, fout)

                # ── CLOSE ────────────────────────────────────────────────
                elif action == 'close':
                    fname = inline[0] if inline else parts[1].strip()
                    fs.Close(fname, open_files, fout)

                # ── WRITE_TO_FILE ────────────────────────────────────────
                elif action == 'write_to_file':
                    # format: write_to_file filename,text[,start]
                    fname = inline[0] if inline else parts[0].split()[1]
                    text  = parts[1].strip().strip('"') if len(parts) > 1 else ""
                    if fname in open_files:
                        with fs.lock:
                            if len(parts) > 2:
                                start = int(parts[2].strip())
                                open_files[fname].Write_to_file(text, start)
                            else:
                                open_files[fname].Write_to_file(text)
                    else:
                        fout.write(f"[ERROR] '{fname}' is not open.\n")

                # ── READ_FROM_FILE ───────────────────────────────────────
                elif action == 'read_from_file':
                    # format: read_from_file filename[,start,size]
                    fname = inline[0] if inline else parts[0].split()[1]
                    if fname in open_files:
                        with fs.lock:
                            if len(parts) >= 3:
                                start = int(parts[1].strip())
                                size  = int(parts[2].strip())
                                open_files[fname].Read_from_file(start, size)
                            else:
                                open_files[fname].Read_from_file()
                    else:
                        fout.write(f"[ERROR] '{fname}' is not open.\n")

                # ── TRUNCATE_FILE ────────────────────────────────────────
                elif action == 'truncate_file':
                    fname    = inline[0] if inline else parts[0].split()[1]
                    max_size = int(parts[1].strip()) if len(parts) > 1 else 0
                    if fname in open_files:
                        with fs.lock:
                            open_files[fname].Truncate_file(max_size)
                    else:
                        fout.write(f"[ERROR] '{fname}' is not open.\n")

                # ── SHOW_MEMORY_MAP ──────────────────────────────────────
                elif action == 'show_memory_map':
                    fs.show_memory_map(fout)

                else:
                    fout.write(f"[ERROR] Unknown command: '{action}'\n")

            except (IndexError, ValueError) as e:
                fout.write(f"[ERROR] Bad arguments for '{action}': {e}\n")
            except Exception as e:
                fout.write(f"[ERROR] {e}\n")

        fout.write(f"\n=== Thread {thread_id} Done ===\n")


# ─── Entry Point ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    """
    LAB 11 → LAB 12:
    The single while-loop is completely replaced.
    We now:
      1. Read k from command line.
      2. Create ONE shared FileSystem (loads sample.dat).
      3. Spawn k threads, each running thread_worker().
      4. Join all threads (wait for all to finish).
      5. Save sample.dat ONCE after all threads are done.
    
    Run with:  python lab12.py 3
    (launches 3 threads reading input_thread1/2/3.txt)
    """
    if len(sys.argv) < 2:
        print("Usage: python lab12.py <k>")
        print("  k = number of threads")
        sys.exit(1)

    k  = int(sys.argv[1])
    fs = FileSystem()

    print(f"[SYSTEM] Launching {k} thread(s)...")

    threads = []
    for i in range(1, k + 1):
        t = threading.Thread(
            target = thread_worker,
            args   = (i, fs),
            name   = f"Thread-{i}"
        )
        threads.append(t)
        t.start()
        print(f"[SYSTEM] Thread {i} started.")

    for t in threads:
        t.join()
        print(f"[SYSTEM] {t.name} finished.")

    fs._save_disk()
    print("[SYSTEM] All threads complete. State saved to sample.dat. Exiting.")