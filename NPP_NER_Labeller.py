# -*- coding: utf-8 -*-
from __future__ import print_function

import json
import os
import traceback

try:
    import Tkinter as tk
    import tkFileDialog as filedialog
    import tkMessageBox as messagebox
except ImportError:  # Python 3
    import tkinter as tk
    from tkinter import filedialog, messagebox

try:
    unicode
except NameError:
    unicode = str  # Python 3


PALETTE = [
    (255, 99, 132), (54, 162, 235), (255, 206, 86), (75, 192, 192),
    (153, 102, 255), (255, 159, 64), (46, 204, 113), (231, 76, 60),
    (52, 152, 219), (155, 89, 182), (241, 196, 15), (26, 188, 156),
    (230, 126, 34), (149, 165, 166), (243, 156, 18), (192, 57, 43),
    (39, 174, 96), (41, 128, 185), (127, 140, 141), (142, 68, 173),
    (22, 160, 133), (211, 84, 0), (44, 62, 80), (52, 73, 94),
    (100, 149, 237), (220, 20, 60), (60, 179, 113), (65, 105, 225),
    (199, 21, 133), (255, 140, 0), (0, 191, 255), (154, 205, 50),
]

INDICATOR_STYLE_ROUNDBOX = 7  # Scintilla round-box indicator style
DEFAULT_INDICATOR_COUNT = 32

APP = None


def _safe_text(value):
    if value is None:
        return u""
    if isinstance(value, unicode):
        return value
    try:
        return unicode(value)
    except Exception:
        return u"%s" % value


def _normalize_span(start, end):
    if start <= end:
        return start, end
    return end, start


def _current_buffer_id():
    return notepad.getCurrentBufferID()


def _current_document_text():
    return editor.getTextRangeFull(0, editor.getLength())


def _color_for_index(index):
    return PALETTE[index % len(PALETTE)]


class NerLabelerApp(object):
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()

        self.win = tk.Toplevel(self.root)
        self.win.title("PythonScript NER Labeler")
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self._alive = True
        self._buffer_id = None
        self._states = {}      # buffer_id -> {"annotations": [...]}
        self._labels = []      # ordered list of label names
        self._label_meta = {}  # label -> {"indicator": int, "color": (r,g,b)}

        self._indicator_base = self._allocate_indicator_block(DEFAULT_INDICATOR_COUNT)
        self._next_indicator = 0

        self._build_ui()
        self._register_callbacks()

        self.load_current_buffer()
        self._focus_window()

    def _allocate_indicator_block(self, count):
        if hasattr(notepad, "allocateIndicator"):
            try:
                return int(notepad.allocateIndicator(count))
            except Exception:
                pass
        return 20  # fallback

    def _build_ui(self):
        outer = tk.Frame(self.win, padx=10, pady=10)
        outer.pack(fill="both", expand=True)

        left = tk.Frame(outer)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        right = tk.Frame(outer)
        right.pack(side="right", fill="both", expand=True)

        tk.Label(left, text="Labels").pack(anchor="w")
        self.label_list = tk.Listbox(left, exportselection=False, height=12)
        self.label_list.pack(fill="both", expand=True)
        self.label_list.bind("<<ListboxSelect>>", self._on_label_select)

        label_entry_row = tk.Frame(left)
        label_entry_row.pack(fill="x", pady=8)
        self.label_entry = tk.Entry(label_entry_row)
        self.label_entry.pack(side="left", fill="x", expand=True)
        tk.Button(label_entry_row, text="Add", command=self.add_label).pack(side="left", padx=(6, 0))

        label_btn_row = tk.Frame(left)
        label_btn_row.pack(fill="x", pady=6)
        tk.Button(label_btn_row, text="Delete", command=self.delete_label).pack(side="left")
        tk.Button(label_btn_row, text="Use selected", command=self.use_selected_label).pack(side="left", padx=(6, 0))

        tk.Label(right, text="Annotations for current document").pack(anchor="w")
        self.ann_list = tk.Listbox(right, exportselection=False, height=12)
        self.ann_list.pack(fill="both", expand=True)
        self.ann_list.bind("<<ListboxSelect>>", self._on_annotation_select)

        ann_btn_row = tk.Frame(right)
        ann_btn_row.pack(fill="x", pady=8)
        tk.Button(ann_btn_row, text="Apply label to selection", command=self.apply_label_to_selection).pack(side="left")
        tk.Button(ann_btn_row, text="Delete selected span", command=self.delete_selected_span).pack(side="left", padx=(6, 0))

        bottom = tk.Frame(self.win, padx=10, pady=10)
        bottom.pack(fill="x")
        self.active_label_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")

        tk.Label(bottom, textvariable=self.active_label_var).pack(anchor="w")
        tk.Label(bottom, textvariable=self.status_var).pack(anchor="w", pady=6)

        bottom_btns = tk.Frame(bottom)
        bottom_btns.pack(fill="x")
        tk.Button(bottom_btns, text="Refresh highlights", command=self.refresh_current_buffer).pack(side="left")
        tk.Button(bottom_btns, text="Export JSONL", command=self.export_current_buffer_jsonl).pack(side="left", padx=(6, 0))
        tk.Button(bottom_btns, text="Close", command=self.close).pack(side="right")

        self.win.geometry("900x520")

    def _register_callbacks(self):
        try:
            notepad.callback(self._on_buffer_activated, [NOTIFICATION.BUFFERACTIVATED])
        except Exception:
            pass

    def _on_buffer_activated(self, args):
        if not self._alive:
            return
        try:
            bid = args.get("bufferID")
            self.load_buffer(bid)
        except Exception:
            self._set_status("Buffer callback error")

    def _focus_window(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            self.win.attributes("-topmost", True)
            self.win.after(150, lambda: self.win.attributes("-topmost", False))
        except Exception:
            pass

    def _set_status(self, text):
        self.status_var.set(text)

    def _current_state(self, buffer_id=None):
        if buffer_id is None:
            buffer_id = self._buffer_id
        if buffer_id not in self._states:
            self._states[buffer_id] = {"annotations": []}
        return self._states[buffer_id]

    def _configure_label_indicator(self, label):
        meta = self._label_meta.get(label)
        if meta is None:
            return
        ind = meta["indicator"]
        color = meta["color"]
        try:
            editor.indicSetStyle(ind, INDICATOR_STYLE_ROUNDBOX)
        except Exception:
            pass
        try:
            editor.indicSetFore(ind, color)
        except Exception:
            pass
        try:
            editor.indicSetUnder(ind, True)
        except Exception:
            pass
        try:
            editor.indicSetAlpha(ind, 45)
        except Exception:
            pass
        try:
            editor.indicSetOutlineAlpha(ind, 220)
        except Exception:
            pass

    def _ensure_label_meta(self, label):
        if label in self._label_meta:
            return self._label_meta[label]

        indicator = self._indicator_base + (self._next_indicator % DEFAULT_INDICATOR_COUNT)
        self._next_indicator += 1
        color = _color_for_index(len(self._labels))
        self._label_meta[label] = {"indicator": indicator, "color": color}
        self._configure_label_indicator(label)
        return self._label_meta[label]

    def _selected_label(self):
        sel = self.label_list.curselection()
        if not sel:
            return None
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._labels):
            return None
        return self._labels[idx]

    def _selected_annotation_index(self):
        sel = self.ann_list.curselection()
        if not sel:
            return None
        idx = int(sel[0])
        state = self._current_state()
        if idx < 0 or idx >= len(state["annotations"]):
            return None
        return idx

    def _refresh_label_list(self):
        selected = self._selected_label()
        self.label_list.delete(0, tk.END)

        state = self._current_state()
        counts = {}
        for ann in state["annotations"]:
            counts[ann["label"]] = counts.get(ann["label"], 0) + 1

        for label in self._labels:
            cnt = counts.get(label, 0)
            self.label_list.insert(tk.END, "%s (%d)" % (label, cnt))

        if selected in self._labels:
            idx = self._labels.index(selected)
            self.label_list.selection_set(idx)
            self.label_list.activate(idx)
            self.label_list.see(idx)
            self.active_label_var.set("Active label: %s" % selected)
        else:
            self.active_label_var.set("Active label: none")

    def _refresh_annotation_list(self):
        self.ann_list.delete(0, tk.END)
        state = self._current_state()
        for ann in state["annotations"]:
            start = ann["start"]
            end = ann["end"]
            label = ann["label"]
            try:
                snippet = editor.getTextRangeFull(start, end)
            except Exception:
                snippet = ""
            snippet = _safe_text(snippet).replace("\r", " ").replace("\n", " ")
            if len(snippet) > 36:
                snippet = snippet[:33] + "..."
            self.ann_list.insert(tk.END, "[%d:%d] %s :: %s" % (start, end, label, snippet))

    def _clear_indicator_layer(self):
        try:
            length = editor.getLength()
        except Exception:
            length = 0

        for meta in self._label_meta.values():
            try:
                editor.setIndicatorCurrent(meta["indicator"])
                editor.indicatorClearRange(0, length)
            except Exception:
                pass

    def _render_current_buffer(self):
        self._clear_indicator_layer()

        state = self._current_state()
        annotations = sorted(state["annotations"], key=lambda a: (a["start"], a["end"], a["label"]))
        for ann in annotations:
            meta = self._label_meta.get(ann["label"])
            if not meta:
                continue
            try:
                editor.setIndicatorCurrent(meta["indicator"])
                editor.indicatorFillRange(ann["start"], ann["end"] - ann["start"])
            except Exception:
                pass

        self._refresh_label_list()
        self._refresh_annotation_list()

    def load_current_buffer(self):
        self.load_buffer(_current_buffer_id())

    def load_buffer(self, buffer_id):
        if buffer_id is None:
            return
        self._buffer_id = buffer_id
        self._current_state(buffer_id)
        self._render_current_buffer()
        self._set_status("Loaded buffer %s" % buffer_id)

    def refresh_current_buffer(self):
        self._render_current_buffer()
        self._set_status("Highlights refreshed")

    def add_label(self):
        label = _safe_text(self.label_entry.get()).strip()
        if not label:
            messagebox.showwarning("NER Labeler", "Enter a label name first.")
            return

        if label not in self._labels:
            self._labels.append(label)
            self._ensure_label_meta(label)

        self.label_entry.delete(0, tk.END)
        self._select_label(label)
        self._refresh_label_list()
        self._set_status("Label ready: %s" % label)

    def _select_label(self, label):
        if label not in self._labels:
            return
        idx = self._labels.index(label)
        self.label_list.selection_clear(0, tk.END)
        self.label_list.selection_set(idx)
        self.label_list.activate(idx)
        self.label_list.see(idx)
        self.active_label_var.set("Active label: %s" % label)

    def use_selected_label(self):
        label = self._selected_label()
        if not label:
            messagebox.showinfo("NER Labeler", "Select a label first.")
            return
        self._set_status("Active label: %s" % label)
        self.active_label_var.set("Active label: %s" % label)

    def delete_label(self):
        label = self._selected_label()
        if not label:
            messagebox.showinfo("NER Labeler", "Select a label to delete.")
            return

        if not messagebox.askyesno("NER Labeler", "Delete label '%s' and all its spans?" % label):
            return

        if label in self._labels:
            self._labels.remove(label)
        if label in self._label_meta:
            del self._label_meta[label]

        for state in self._states.values():
            state["annotations"] = [a for a in state["annotations"] if a["label"] != label]

        self._render_current_buffer()
        self._set_status("Deleted label: %s" % label)

    def apply_label_to_selection(self):
        label = self._selected_label()
        if not label:
            messagebox.showinfo("NER Labeler", "Select a label first.")
            return

        start = editor.getSelectionStart()
        end = editor.getSelectionEnd()
        start, end = _normalize_span(start, end)

        if start == end:
            messagebox.showinfo("NER Labeler", "Select some text first.")
            return

        state = self._current_state()
        ann = {"start": start, "end": end, "label": label}

        replaced = False
        for i, existing in enumerate(state["annotations"]):
            if (existing["start"] == start and
                existing["end"] == end and
                existing["label"] == label):
                state["annotations"][i] = ann
                replaced = True
                break
        if not replaced:
            state["annotations"].append(ann)

        self._render_current_buffer()
        self._set_status("Applied %s to [%d:%d]" % (label, start, end))

    def delete_selected_span(self):
        idx = self._selected_annotation_index()
        if idx is None:
            messagebox.showinfo("NER Labeler", "Select a span first.")
            return

        state = self._current_state()
        ann = state["annotations"][idx]
        del state["annotations"][idx]
        self._render_current_buffer()
        self._set_status("Deleted span [%d:%d] %s" % (ann["start"], ann["end"], ann["label"]))

    def export_current_buffer_jsonl(self):
        text = _current_document_text()
        state = self._current_state()
        spans = [[a["start"], a["end"], a["label"]] for a in sorted(
            state["annotations"], key=lambda a: (a["start"], a["end"], a["label"])
        )]

        default_name = "annotations.jsonl"
        try:
            filename = notepad.getCurrentFilename()
            if filename and filename != "new 1":
                base = os.path.splitext(os.path.basename(filename))[0]
                default_name = base + ".jsonl"
        except Exception:
            pass

        path = filedialog.asksaveasfilename(
            parent=self.win,
            title="Export current document as JSONL",
            defaultextension=".jsonl",
            initialfile=default_name,
            filetypes=[("JSONL", "*.jsonl"), ("All files", "*.*")]
        )
        if not path:
            return

        payload = [text, spans]
        line = json.dumps(payload, ensure_ascii=False)

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(line)
                f.write("\n")
        except TypeError:
            import codecs
            with codecs.open(path, "w", "utf-8") as f:
                f.write(line)
                f.write(u"\n")

        self._set_status("Exported to %s" % path)

    def _on_label_select(self, event):
        label = self._selected_label()
        if label:
            self.active_label_var.set("Active label: %s" % label)

    def _on_annotation_select(self, event):
        pass

    def close(self):
        self._alive = False
        try:
            self.win.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        global APP
        APP = None


def _on_buffer_activated(args):
    global APP
    if APP is None:
        return
    try:
        bid = args.get("bufferID")
        APP.load_buffer(bid)
    except Exception:
        pass


def main():
    global APP
    try:
        if APP is not None and getattr(APP, "_alive", False):
            APP._focus_window()
            return

        APP = NerLabelerApp()
        APP.root.mainloop()
    except Exception:
        try:
            console.write(traceback.format_exc())
        except Exception:
            pass
        raise


main()
