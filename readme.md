A small webui to automatically fetch a remote pair code for a headless PS4 setup<br/>
This works by combining OCR and a NanoKVM with can do HID injection, this setup is somehow fragile as different fonts/item positions might require code adjustment<br/>

# Features
- Read remote pair code from PS4<br>
- Target specific PS4 user<br>
- Web interface<br>

# Planned Features
- Web authentication <br>
- Autorun jb (find jb app via image comparison)<br>

# Important
This approach is very timing dependent and it was tested in a PS4 with an SSD upgrade, if your PS4 is slower you might need to increase keystrokes delay to prevent issues<br>
# Setup
## NanoKVM lite
- Connect the NanoKVM into the PS4<br>
- Copy the folders inside kvm into /etc/kvm<br>
- Setup a static ip<br>

## Host
- Setup a static ip
- Install Python if you do not have it<br>
- Install project requirements<br>
- In project root create a file named config.json, with the following keys:
    - kvm_ip -> NanoKVM static ip<br>
    - username -> NanoKVM webui login user (by default is admin)<br>
    - password -> NanoKVM webui login password (by default is admin)<br>
    - userlist -> A list of the PS4 users you want to expose<br>
    - console_ip -> PS4 Console IP<br>
- Run main.py<br>

# Usage
- Open http://HOST_IP:17329 in any browser<br>
- Select user and wait for port to appear<br>
