import csv
import datetime
import json
import os
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEACHERS_CSV = os.path.join(BASE_DIR, "teachers.csv")
GRADES_CSV = os.path.join(BASE_DIR, "students.csv")
HTML_FILE = os.path.join(BASE_DIR, "client.html")

DB_LOCK = threading.Lock()
SESSIONS = {}  # token -> teacher_uid

# He so diem thanh phan: CC 10%, TH 30%, GK 20%, CK 40%
W_CC, W_TH, W_GK, W_CK = 0.10, 0.30, 0.20, 0.40


def get_lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def calc_summary(cc, th, gk, ck):
    tk10 = round(cc * W_CC + th * W_TH + gk * W_GK + ck * W_CK, 2)
    if tk10 >= 9.0:
        return tk10, 4.0, "A+"
    elif tk10 >= 8.5:
        return tk10, 3.7, "A"
    elif tk10 >= 8.0:
        return tk10, 3.5, "B+"
    elif tk10 >= 7.0:
        return tk10, 3.0, "B"
    elif tk10 >= 6.5:
        return tk10, 2.5, "C+"
    elif tk10 >= 5.5:
        return tk10, 2.0, "C"
    elif tk10 >= 5.0:
        return tk10, 1.5, "D+"
    elif tk10 >= 4.0:
        return tk10, 1.0, "D"
    return tk10, 0.0, "F"


def init_default_teachers():
    if os.path.exists(TEACHERS_CSV):
        return
    rows = [
        {
            "uid": "GV001",
            "password": "123456",
            "ho_ten": "TS. Nguyen Van An",
            "bo_mon": "Khoa hoc May tinh & AI",
            "email": "nvan@demo.edu.vn",
            "classes": "26CTT1TN|26CTT1"
        },
        {
            "uid": "GV002",
            "password": "123456",
            "ho_ten": "ThS. Tran Minh Khoa",
            "bo_mon": "Cong nghe Phan mem",
            "email": "tmkhoa@demo.edu.vn",
            "classes": "26CTT2|26CTT3|26CTT4|26CTT5|26CTT6"
        }
    ]
    with open(TEACHERS_CSV, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["uid", "password", "ho_ten", "bo_mon", "email", "classes"])
        writer.writeheader()
        writer.writerows(rows)


def save_teachers(teachers_dict):
    with open(TEACHERS_CSV, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["uid", "password", "ho_ten", "bo_mon", "email", "classes"])
        writer.writeheader()
        for uid in sorted(teachers_dict.keys()):
            t = teachers_dict[uid]
            writer.writerow({
                "uid": t["uid"],
                "password": t["password"],
                "ho_ten": t["ho_ten"],
                "bo_mon": t["bo_mon"],
                "email": t["email"],
                "classes": "|".join(t["classes"])
            })


def init_default_grades():
    if os.path.exists(GRADES_CSV):
        return
    sample_students = [
        ("26120001", "Trieu Thai Thinh", "26CTT1TN", 10.0, 9.5, 9.0, 9.2),
        ("26120002", "Nguyen Hoang Nam", "26CTT1TN", 9.5, 8.8, 8.5, 8.7),
        ("26120003", "Le Thi Minh Anh", "26CTT1TN", 10.0, 9.0, 8.8, 9.1),
        ("26120004", "Pham Quoc Huy", "26CTT1TN", 9.0, 8.0, 7.5, 8.2),
        ("26120005", "Vo Ngoc Thao Vy", "26CTT1TN", 9.5, 8.5, 8.0, 8.4),
        ("26120101", "Tran Gia Bao", "26CTT1", 8.5, 7.5, 7.0, 7.8),
        ("26120102", "Dang Thu Ha", "26CTT1", 9.0, 8.2, 7.8, 8.0),
        ("26120103", "Huynh Tan Phat", "26CTT1", 7.0, 6.5, 6.0, 6.8),
        ("26120104", "Bui Khanh Linh", "26CTT1", 9.5, 8.8, 8.2, 8.5),
        ("26120201", "Do Minh Quan", "26CTT2", 8.0, 7.0, 6.5, 7.2),
        ("26120202", "Nguyen Ngoc Han", "26CTT2", 9.0, 8.5, 8.0, 8.3),
        ("26120203", "Hoang Duc Anh", "26CTT2", 6.5, 6.0, 5.5, 6.0),
        ("26120204", "Ngo Phuong Uyen", "26CTT2", 9.5, 9.0, 8.5, 8.9),
        ("26120301", "Phan Thanh Tung", "26CTT3", 8.5, 7.8, 7.2, 7.6),
        ("26120302", "Vu Mai Phuong", "26CTT3", 9.0, 8.4, 7.9, 8.1),
        ("26120303", "Ly Gia Kiet", "26CTT3", 7.5, 6.8, 6.5, 7.0),
    ]
    with open(GRADES_CSV, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["mssv", "ho_ten", "lop", "cc", "th", "gk", "ck"])
        writer.writeheader()
        for mssv, ho_ten, lop, cc, th, gk, ck in sample_students:
            writer.writerow({
                "mssv": mssv, "ho_ten": ho_ten, "lop": lop,
                "cc": cc, "th": th, "gk": gk, "ck": ck
            })


def load_teachers():
    teachers = {}
    with open(TEACHERS_CSV, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            uid = row["uid"].strip()
            teachers[uid] = {
                "uid": uid,
                "password": row["password"].strip(),
                "ho_ten": row["ho_ten"].strip(),
                "bo_mon": row["bo_mon"].strip(),
                "email": row["email"].strip(),
                "classes": [c.strip() for c in row["classes"].split("|") if c.strip()]
            }
    return teachers


def load_grades():
    grades = {}
    with open(GRADES_CSV, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            mssv = row["mssv"].strip()
            cc, th, gk, ck = float(row["cc"]), float(row["th"]), float(row["gk"]), float(row["ck"])
            tk10, tk4, xep_loai = calc_summary(cc, th, gk, ck)
            grades[mssv] = {
                "mssv": mssv,
                "ho_ten": row["ho_ten"].strip(),
                "lop": row["lop"].strip(),
                "cc": cc, "th": th, "gk": gk, "ck": ck,
                "tk10": tk10, "tk4": tk4, "xep_loai": xep_loai
            }
    return grades


def save_grades(grades_dict):
    with open(GRADES_CSV, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["mssv", "ho_ten", "lop", "cc", "th", "gk", "ck"])
        writer.writeheader()
        for mssv in sorted(grades_dict.keys()):
            sv = grades_dict[mssv]
            writer.writerow({
                "mssv": sv["mssv"], "ho_ten": sv["ho_ten"], "lop": sv["lop"],
                "cc": f"{sv['cc']:.2f}", "th": f"{sv['th']:.2f}",
                "gk": f"{sv['gk']:.2f}", "ck": f"{sv['ck']:.2f}"
            })


init_default_teachers()
init_default_grades()
TEACHERS_DB = load_teachers()
GRADES_DB = load_grades()


class EstudyAPIHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _log(self, status_code, detail=""):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        ip = self.client_address[0]
        extra = f" ({detail})" if detail else ""
        print(f"[{now}] {ip:<15} | {self.command:<6} {self.path:<32} -> HTTP {status_code}{extra}")

    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def _send_json(self, status_code, payload, detail=""):
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status_code)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self._log(status_code, detail)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _get_auth_teacher(self):
        auth_header = self.headers.get("Authorization", "").strip()
        if not auth_header.startswith("Bearer "):
            return None, None
        token = auth_header[7:].strip()
        uid = SESSIONS.get(token)
        if not uid or uid not in TEACHERS_DB:
            return None, None
        return token, TEACHERS_DB[uid]

    def _public_teacher(self, t):
        return {
            "uid": t["uid"],
            "ho_ten": t["ho_ten"],
            "bo_mon": t["bo_mon"],
            "email": t["email"],
            "classes": t["classes"]
        }

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path in ("/", "/index.html", "/client.html"):
            if os.path.exists(HTML_FILE):
                with open(HTML_FILE, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self._send_cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                self._log(200, "Phat giao dien client.html")
            else:
                self._send_json(404, {"status": "error", "message": "Khong tim thay tep client.html"})
            return

        _, teacher = self._get_auth_teacher()
        if not teacher:
            self._send_json(401, {"status": "error", "message": "Vui long dang nhap de truy cap."})
            return

        if path == "/api/me":
            self._send_json(200, {"status": "success", "teacher": self._public_teacher(teacher)})
            return

        if path == "/api/classes":
            with DB_LOCK:
                class_list = []
                for lop in teacher["classes"]:
                    sv_list = [sv for sv in GRADES_DB.values() if sv["lop"] == lop]
                    avg_tk10 = round(sum(s["tk10"] for s in sv_list) / len(sv_list), 2) if sv_list else 0.0
                    passed = sum(1 for s in sv_list if s["tk10"] >= 5.0)
                    class_list.append({
                        "lop": lop,
                        "si_so": len(sv_list),
                        "diem_tb": avg_tk10,
                        "so_dat": passed
                    })
            self._send_json(200, {"status": "success", "data": class_list}, f"{teacher['uid']} xem danh sach lop")
            return

        if path == "/api/grades":
            lop_filter = query.get("lop", [""])[0].strip()
            with DB_LOCK:
                allowed = set(teacher["classes"])
                if lop_filter:
                    if lop_filter not in allowed:
                        self._send_json(403, {"status": "error", "message": f"Ban khong phu trach lop {lop_filter}."})
                        return
                    data = [sv for sv in GRADES_DB.values() if sv["lop"] == lop_filter]
                else:
                    data = [sv for sv in GRADES_DB.values() if sv["lop"] in allowed]
                data.sort(key=lambda x: x["mssv"])
            self._send_json(200, {"status": "success", "total": len(data), "data": data}, f"{teacher['uid']} tai bang diem")
            return

        self._send_json(404, {"status": "error", "message": "Endpoint khong ton tai."})

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")

        if path == "/api/login":
            try:
                body = self._read_json()
                uid = str(body.get("uid", "")).strip().upper()
                password = str(body.get("password", "")).strip()
                teacher = TEACHERS_DB.get(uid)
                if not teacher or teacher["password"] != password:
                    self._send_json(401, {"status": "error", "message": "Sai UID hoac mat khau giang vien."}, f"Dang nhap that bai: {uid}")
                    return

                token = secrets.token_hex(16)
                SESSIONS[token] = uid
                self._send_json(200, {
                    "status": "success",
                    "token": token,
                    "teacher": self._public_teacher(teacher)
                }, f"Dang nhap thanh cong: {uid}")
            except Exception as e:
                self._send_json(400, {"status": "error", "message": f"Du lieu khong hop le: {e}"})
            return

        if path == "/api/forgot-password":
            try:
                body = self._read_json()
                uid = str(body.get("uid", "")).strip().upper()
                email = str(body.get("email", "")).strip().lower()
                new_password = str(body.get("new_password", "")).strip()

                if not uid or not email or not new_password:
                    self._send_json(400, {"status": "error", "message": "Vui long nhap day du UID, Email va mat khau moi."})
                    return
                if len(new_password) < 6:
                    self._send_json(400, {"status": "error", "message": "Mat khau moi phai co it nhat 6 ky tu."})
                    return

                with DB_LOCK:
                    teacher = TEACHERS_DB.get(uid)
                    if not teacher or teacher["email"].strip().lower() != email:
                        self._send_json(400, {"status": "error", "message": "UID hoac Email khong khop voi ho so giang vien."})
                        return
                    teacher["password"] = new_password
                    save_teachers(TEACHERS_DB)

                self._send_json(200, {
                    "status": "success",
                    "message": "Dat lai mat khau thanh cong! Ban co the dang nhap bang mat khau moi."
                }, f"Reset mat khau thanh cong: {uid}")
            except Exception as e:
                self._send_json(400, {"status": "error", "message": f"Loi xu ly: {e}"})
            return

        if path == "/api/change-password":
            _, teacher = self._get_auth_teacher()
            if not teacher:
                self._send_json(401, {"status": "error", "message": "Vui long dang nhap de doi mat khau."})
                return
            try:
                body = self._read_json()
                old_password = str(body.get("old_password", "")).strip()
                new_password = str(body.get("new_password", "")).strip()

                if not old_password or not new_password:
                    self._send_json(400, {"status": "error", "message": "Vui long nhap mat khau hien tai va mat khau moi."})
                    return
                if len(new_password) < 6:
                    self._send_json(400, {"status": "error", "message": "Mat khau moi phai co it nhat 6 ky tu."})
                    return

                with DB_LOCK:
                    if teacher["password"] != old_password:
                        self._send_json(400, {"status": "error", "message": "Mat khau hien tai khong dung."})
                        return
                    teacher["password"] = new_password
                    save_teachers(TEACHERS_DB)

                self._send_json(200, {
                    "status": "success",
                    "message": "Doi mat khau thanh cong!"
                }, f"Doi mat khau thanh cong: {teacher['uid']}")
            except Exception as e:
                self._send_json(400, {"status": "error", "message": f"Loi xu ly: {e}"})
            return

        if path == "/api/logout":
            token, _ = self._get_auth_teacher()
            if token and token in SESSIONS:
                del SESSIONS[token]
            self._send_json(200, {"status": "success", "message": "Da dang xuat."})
            return

        self._send_json(404, {"status": "error", "message": "Endpoint POST khong hop le."})

    def do_PUT(self):
        _, teacher = self._get_auth_teacher()
        if not teacher:
            self._send_json(401, {"status": "error", "message": "Phien dang nhap khong hop le."})
            return

        path = urlparse(self.path).path.rstrip("/")
        if not path.startswith("/api/grades/"):
            self._send_json(404, {"status": "error", "message": "Endpoint PUT khong hop le."})
            return

        mssv = unquote(path.split("/api/grades/", 1)[1]).strip()
        try:
            body = self._read_json()
            cc, th, gk, ck = float(body.get("cc")), float(body.get("th")), float(body.get("gk")), float(body.get("ck"))
            for val in (cc, th, gk, ck):
                if not (0.0 <= val <= 10.0):
                    self._send_json(400, {"status": "error", "message": "Diem thanh phan phai tu 0.0 den 10.0."})
                    return

            with DB_LOCK:
                sv = GRADES_DB.get(mssv)
                if not sv:
                    self._send_json(404, {"status": "error", "message": f"Khong tim thay MSSV {mssv}."})
                    return
                if sv["lop"] not in teacher["classes"]:
                    self._send_json(403, {"status": "error", "message": "Ban khong co quyen sua diem sinh vien lop khac."})
                    return

                tk10, tk4, xep_loai = calc_summary(cc, th, gk, ck)
                sv.update({
                    "cc": round(cc, 2), "th": round(th, 2),
                    "gk": round(gk, 2), "ck": round(ck, 2),
                    "tk10": tk10, "tk4": tk4, "xep_loai": xep_loai
                })
                save_grades(GRADES_DB)
                updated = dict(sv)

            self._send_json(200, {
                "status": "success",
                "message": f"Da luu diem thanh phan cho {mssv}.",
                "data": updated
            }, f"{teacher['uid']} sua diem {mssv}")
        except Exception as e:
            self._send_json(400, {"status": "error", "message": f"Loi cap nhat diem: {e}"})


def run_server(host="0.0.0.0", port=8080):
    lan_ip = get_lan_ip()
    server = ThreadingHTTPServer((host, port), EstudyAPIHandler)
    print("=" * 68)
    print("[eStudy SERVER] Khoi dong thanh cong!")
    print(f"[eStudy SERVER] Du lieu giang vien: {os.path.basename(TEACHERS_CSV)} ({len(TEACHERS_DB)} tai khoan)")
    print(f"[eStudy SERVER] Du lieu bang diem:  {os.path.basename(GRADES_CSV)} ({len(GRADES_DB)} sinh vien)")
    print(f"[eStudy SERVER] Truy cap tren may nay: http://127.0.0.1:{port}")
    print(f"[eStudy SERVER] Truy cap cung mang LAN: http://{lan_ip}:{port}")
    print("=" * 68)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[eStudy SERVER] Da dung Server.")
        server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    run_server(host="0.0.0.0", port=port)
