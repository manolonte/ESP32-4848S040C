## Egg timer

## Architecture
- python3 and OO
- integrated with launcher

## Features
- Full featured egg timer with configurable timer with 2 minutes, 3 minutes, 4.5 minutes, 10 minutes, 15 minutes, 20 minutes, 30 minutes, 60 minutes buttons
- backward counter is shown on screen
- at the end of the count, a pleasant sound is played (WAV alarm). Look inside beep example in launcher for programming that
- multiple alarm WAV files can be deployed (`/sd/eggtimer/alarm1.wav`, `/sd/eggtimer/alarm2.wav`, ...); the user can choose the alarm sound from the app
- the last selected alarm sound is remembered (stored in a config file on SD: `/sd/eggtimer/eggtimer.cfg`)
- app lives in its own directory (`eggtimer/`) with `main.py` entrypoint
