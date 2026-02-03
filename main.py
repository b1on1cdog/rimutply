import requests
from flask import Flask
from flask import send_from_directory, jsonify, request
from PIL import Image, ImageFile
from io import BytesIO
import subprocess
import json
import pytesseract
import urllib.parse
import os
from waitress import serve
import re
import socket
import time

SERVER_PORT = 17329

config = {}
with open('config.json', 'r') as file:
    config = json.load(file)

app = Flask(__name__)

CONSOLE_IP = config["console_ip"]
KVM_BASE_URL = f"http://{config["kvm_ip"]}"

# To-do: increase time per number of users
COOLDOWN = 30
STREAM_URL = f"{KVM_BASE_URL}/api/stream/mjpeg"
SCRIPT_URL = f"{KVM_BASE_URL}/api/vm/script/run"
PWSECKEY = "nanokvm-sipeed-2024"

last_start = time.monotonic() - 10

#def cooldown_remaining():
#    ''' returns remaining time for cooldown '''
#    return COOLDOWN - (time.monotonic() - last_start)

def can_start():
    ''' returns whether is safe to start another sequence '''
    return time.monotonic() - last_start >= COOLDOWN

def is_ps4_awake() -> bool:
    ''' returns whether ps4 is awake '''
    try:
        with socket.create_connection((CONSOLE_IP, 9295), 0.3):
            return True
    except:
        return False

def encrypt_password(password: str) -> str:
    proc = subprocess.run(
        [
            "openssl",
            "enc",
            "-aes-256-cbc",
            "-base64",
            "-salt",
            "-md", "md5",
            "-pass", f"pass:{PWSECKEY}"
        ],
        input=password.encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True
    )
    return urllib.parse.quote(proc.stdout.decode().strip())

def nanokvm_login(username: str, password: str) -> requests.Session:
    ''' Login in NanoKVM api '''
    LOGIN_URL = f"{KVM_BASE_URL}/api/auth/login"
    session = requests.Session()
    password = encrypt_password(password)
    # 1️⃣ Login
    login_payload = {
        "username": username,
        "password": password
    }

    login = session.post(LOGIN_URL, json=login_payload, timeout=5)
    login.raise_for_status()

    if not login.ok:
        raise RuntimeError("Login failed")
    
    login_data = json.loads(login.content)
    token = login_data["data"]["token"]
    #print(login.content)
    session.headers = {"Cookie": f"nano-kvm-token={token}"}
    session.cookies.set('nano-kvm-token', token)
    return session

def capture_image_from_kvm(session: requests.Session) -> ImageFile:
    ''' Returns an image from KVM '''
    response = session.get(STREAM_URL, stream=True, timeout=5)
    if response.headers.get("Content-Type", "").startswith("application/json"):
        print("JSON response:", response.text)
        raise RuntimeError("NanoKVM returned JSON instead of image")
    buffer = b""
    image = None
    for chunk in response.iter_content(chunk_size=4096):
        buffer += chunk

        start = buffer.find(b"\xff\xd8")  # JPEG SOI
        end = buffer.find(b"\xff\xd9")    # JPEG EOI

        if start != -1 and end != -1 and end > start:
            #print("Got image")
            jpeg = buffer[start:end + 2]
            response.close()
            return Image.open(BytesIO(jpeg))
    return image

def run_script(session: requests.session, script_name: str):
    ''' execute NanoKVM script '''
    session.post(SCRIPT_URL, stream=True, json={
        "type": "foreground",
        "name": script_name
    }, timeout=25)

def get_remote_play_code(session: requests.Session, retry: bool = True) -> str:
    ''' crop remote code display image from NanoKVM '''
    run_script(session, "remote_play_code.sh")
    image = capture_image_from_kvm(session)
    # Crop parameters
    X = 756
    Y = 536
    W = 400
    H = 100

    cropped = image.crop((X, Y, X + W, Y + H))
    # Save result
    cropped.save("cropped.png")
    cropped = cropped.convert("L")
    text = pytesseract.image_to_string(cropped, config="--psm 6 -c tessedit_char_whitelist=0123456789" ).strip()
    if len(text) != 8 and retry:
        print("Bad code, retrying....")
        time.sleep(0.2)
        return get_remote_play_code(session, False)
    print(text)
    return text

def get_user_picture(image: ImageFile) -> ImageFile:
    ''' [PS4] Stores user profile picture '''
    W = 256
    H = 256
    X = 842
    Y = 462
    return image.crop((X, Y, X + W, Y + H))

def get_current_username(session: requests.Session):
    ''' (NanoKVM) crop current username from change user screen '''
    image = capture_image_from_kvm(session)

    # Crop parameters [PS4]
    X = 845 # position_x
    Y = 724 # position_y
    #Y = 710 # position_y
    W = 242 # Width
    H = 46 # Height

    cropped = image.crop((X, Y, X + W, Y + H))
    cropped = cropped.convert("L")
    picture = get_user_picture(image)
    text = pytesseract.image_to_string(cropped, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789" ).strip()
    username = normalize_username(text)
    picture.save(os.path.join( "profile",f"{username}.png"))
    return username

def normalize_username(s: str) -> str:
    ''' Simplify string for OCR usage '''
    s = s.lower().strip()

    # Workaround for common OCR mistakes
    s = s.replace("l", "1").replace("i", "1")
    s = s.replace("o", "0")
    s = re.sub(r"[^a-z0-9]", "", s)
    return s

def change_user(session: requests.Session, username:str) -> list:
    ''' (NanoKVM) selects an username'''
    run_script(session, "change_user.sh")
    current_username: str = ""
    previous_username: str = ""
    username = normalize_username(username)
    userlist: list = []
    time.sleep(1)
    while current_username != username:
        current_username = get_current_username(session)
        print(f"current: {current_username} | target {username} | previous {previous_username}")
        if current_username == username:
            run_script(session, "enter.sh")
            userlist.append(username)
            break
        if current_username == previous_username:
            # if username did not change, it means there are not more users in the console
            print("User not found")
            break
        userlist.append(current_username)
        previous_username = current_username
        # Try another user
        run_script(session, "right.sh")
    return userlist

def get_code_for_user(username: str):
    ''' Generates a remote play code for a particular user '''
    session = nanokvm_login(config["username"], config["password"])
    change_user(session, username)
    time.sleep(1.5)
    code = get_remote_play_code(session)
    return code

def get_userlist():
    ''' return a list of users '''
    return config["userlist"]

@app.route('/profile/<username>')
def profile_picture(username):
    ''' serve picture asset '''
    asset_img = f"{normalize_username(username)}.png"
    asset_dir = "profile"
    if not os.path.exists(os.path.join(asset_dir, asset_img)):
        asset_img = "default.png"
    print(f"Serving {asset_img}")
    return send_from_directory(asset_dir, asset_img)

@app.route('/code/<username>')
def pair_code_controller(username):
    ''' return pair code '''
    global last_start
    if not can_start():
        return jsonify({"error" : "busy"})
    last_start = time.monotonic()
    username = normalize_username(username)
    code = get_code_for_user(username)
    if code.isdigit() and len(code) == 8:
        last_start = 0#Bypass cooldown
    response = {
        "code" : code
    }
    return jsonify(response)

@app.route('/users')
def userlist_controller():
    '''return user list'''
    return jsonify(get_userlist())

@app.route('/wake', methods=["GET", "POST"])
def wake_controller():
    ''' Wakes or retrieve PS4 wake status '''
    print(f"PS4 Awake: {is_ps4_awake()}")
    if request.method == "GET":
        return jsonify({"wake" : is_ps4_awake()})
    else:
        return jsonify({"status": 501})

@app.route('/')
def index():
    ''' index page '''
    serve_dir = "web"
    return send_from_directory(serve_dir, "index.html")
def main():
    ''' app entrypoint'''
    serve(app, host="0.0.0.0", port=SERVER_PORT)

if __name__ == "__main__":
    main()
