"""
CR-Bot: Simple rule-based chatbot (single file)
- Uses functions, if-elif rules, input/output, and a loop that exits on 'bye'
"""

from datetime import datetime


def normalize_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def get_response(message: str) -> str:
    msg = normalize_text(message)

    # Exit intents (response still shown; loop exits in main)
    if msg in ("bye", "goodbye", "see you", "exit", "quit"):
        return "Goodbye!"

    # Greetings and basics
    if msg in ("hello", "hi", "hey"):
        return "Hi!"
    elif msg in ("how are you", "how are you doing", "how's it going"):
        return "I'm fine, thanks!"

    # Bot identity
    if msg in ("what is your name", "what's your name", "who are you", "name"):
        return "I'm CR-Bot."

    # Helpful extras
    if msg in ("time", "what time is it"):
        return datetime.now().strftime("The current time is %I:%M %p").lstrip("0")
    if msg in ("date", "what's the date", "today's date"):
        return datetime.now().strftime("Today's date is %A, %B %d, %Y")

    # Custom mapping example
    if msg == "laxma reddy":
        return "kareem lal"

    # Help
    if msg in ("help", "commands", "menu", "what can you do"):
        return (
            "Try: 'hello', 'how are you', 'time', 'date', 'what is your name', or 'bye'. "
            "Custom: 'laxma reddy'"
        )

    # Fallback
    return "I'm not sure how to respond to that. Type 'help' to see options."


def run_chatbot() -> None:
    print("CR-Bot: Hello! I'm CR-Bot. Type 'help' for options. Type 'bye' to exit.")
    while True:
        try:
            user_input = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print("\nCR-Bot: Goodbye!")
            break

        response = get_response(user_input)
        print(f"CR-Bot: {response}")

        if normalize_text(user_input) in ("bye", "goodbye", "see you", "exit", "quit"):
            break


if __name__ == "__main__":
    run_chatbot()
