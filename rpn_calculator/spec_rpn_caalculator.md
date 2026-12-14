# RPN Calculator specifications
## Architecture
- Python3 is the language
- Use object orientation
- modularize for reusing and ease of maintenance
- integrate with launcher
- app lives in its own directory (`rpn_calculator/`) with `main.py` entrypoint

## Features
- Implement a basic (but expandible) RPN calculator
- Divide the screen in two sections: 
    - upper section: 10 lines display for stack and current edited line
    - lower section: keyboard with numbers, basic arithmetic operations, enter buttion, basic stack operations (swap, drop, clear), and a button to switch to a second alphanumeric keyboard
- Operations are done when clicking on the arithmetic button (for instance, we enter 1, we enter 2, we click + and it adds 1 + 2)
- This is the basic implementation. We will expand it with more operations later
- We want to implement functions like "sin" for a sin math operation. The implementation will be in python, and writing "sin" in the alphanumeric keyboard and pressing enter will calculate the sin of the lower stack position, or writing "1 sin" + enter will calculate the sin of 1. Implement this sin function as an example.

