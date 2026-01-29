import requests
from PIL import Image, ImageFile
from io import BytesIO
import subprocess
import json
import pytesseract
import urllib.parse
import os
import re
import time

config = {}
with open('config.json', 'r') as file:
    config = json.load(file)

KVM_BASE_URL = f"http://{config["kvm_ip"]}"
STREAM_URL = f"{KVM_BASE_URL}/api/stream/mjpeg"
SCRIPT_URL = f"{KVM_BASE_URL}/api/vm/script/run"
PWSECKEY = "nanokvm-sipeed-2024"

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
    picture.save(os.path.join( "profile",f"{text}.png"))
    return text

def normalize_username(s: str) -> str:
    ''' Simplify string for OCR usage '''
    s = s.lower().strip()

    # Fix common OCR mistakes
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
    while current_username != username:
        current_username = normalize_username(get_current_username(session))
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
    code = get_remote_play_code(session)
    return code

def get_userlist():
    ''' return a list of users '''
    return config["userlist"]

get_code_for_user("b1on1cdog")