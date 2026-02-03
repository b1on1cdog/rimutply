Web utility to automatically fetch a remote pair code for a headless PS4 setup<br/>
This works by combining OCR and a NanoKVM which can do HID emulation and video capture<br/>

> [!IMPORTANT]
> This project relies on HID emulation, which can **trigger unintended key presses or actions** if something goes wrong.
>  
> Use at your own risk. This software is provided **as-is**, and the author assumes **no liability for data loss, device damage, or system misbehavior**.

> [!NOTE]  
> HID emulation is timing dependent, kvm scripts adjustments are needed if your console is slower than the hardware i used as reference during development<br>

# Features
- Read remote pair code from PS4<br>
- Target specific PS4 user<br>
- Web interface<br>

# Planned Features
- A loading bar <br>
- Web authentication <br>
- Configuration via web<br>
- SQLite instead of JSON file<br>
- Wake device from sleep <br>
- Autorun jb (find jb app via image comparison)<br>

# Usage
- Open http://HOST_IP:17329 in any browser<br>
- Select user and wait for remote play code to appear<br>

# Setup
It is recommended to setup a static IP in all involved devices (NanoKVM, PS4 and PC Host)<br>

## NanoKVM lite
- Copy the content inside this project /kvm/ into NanoKVM /etc/kvm/<br>
- Connect the NanoKVM into the PS4<br>

## Host
- Install Python if you do not have it<br>
- Install project requirements<br>
- In project root create a file named config.json, with the following keys:
    - kvm_ip -> NanoKVM static ip<br>
    - username -> NanoKVM webui login user (by default is admin)<br>
    - password -> NanoKVM webui login password (by default is admin)<br>
    - userlist -> A list of the PS4 users you want to expose<br>
    - console_ip -> PS4 Console IP<br>
- Run main.py<br>
