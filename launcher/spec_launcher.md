## Program launcher specification
### Architectural restrictions
- this is a program for ESP32 micropython devices
- a main program `main.py` will call other, arbitrary programs stored on the sd card, mounted as `/sd`
- at boot, `main.py` should connect to the wifi, taking the SSID name and key from `/wifi_key` file
- sample code for touch screen, wifi and sd card can be taken from demo/main.py
- all code for this program should be created under "launcher" directory

### Functionalities
- A main screen should appear on boot with basic system information (IP address, Board data, free memory, free disk space on flash and sd card), and a button for accessing the menu
- After accessing the menu, a second page appears with a menu
- Every runnable app lives in its own directory inside `/sd` (for example `/sd/eggtimer/`)
- Each app directory must contain a `main.py` entrypoint
- The app `main.py` should contain a short pydoc line at the beginning with the description to be shown in the menu
- The launcher discovers app directories in `/sd`, reads each app's `main.py` pydoc for the menu label, and executes that `main.py` when selected
- Each app menu button uses a different color per app. The color is stored in the app `main.py` header (for example `# color: #E64646`) to make it permanent. If an app has no color yet, the launcher assigns one and writes it to the app header.
- When app execution finishes, the menu should be displayed again

### Plan
- create the main.py file with the specification above
- create a couple of sample secondary modules to be deployed on /sd so they appear in the menu
- deploy all files to the device
- reset the device to see the result
- override the confirmation restriction in AGENTS.md for the tasks above. Only ask if something outside these tasks has to be done.

