GREETINGS = {"en": "Hello", "de": "Hallo", "sq": "Përshëndetje"}


def greet(name: str, lang: str = "en") -> str:
    return f"{GREETINGS.get(lang, GREETINGS['en'])}, {name}!"
