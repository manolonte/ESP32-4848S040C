## Architecture
This module should be integrated in the launcher application (../launcher) as a callable script from the menu, reusing the hw module

## Requirements
- The program should connect to lichess site with user "manolonte" and the personal token stored in ../.lichess_token
- Shows a menu for choosing the side (black/white) and the type of match, including playing against the computer and if the match is scored
- After choosing that, should show the board with two dimensional pieces and the user side below
- User pieces should be movable by clicking on the piece and then on the destination square
- Opponent pieces should be moved automatically
- For every move (opponent/user) a trace on the board should be left
- Opponent and user score should be shown before the match and after the match.
- Buttons for resigning, taking back and proposing draw should appear in the bottom
## References
API documentation can be found here: https://lichess.org/api
API modules for python can be found there
Reuse any python code you can find in the internet, adapting it to our launcher architecture


