import requests
from rich.align import Align
from rich.console import Console, Group
from rich.progress import BarColumn, Progress
from rich.text import Text

console = Console()


def run():
    word: str = api_call().lower()

    progress = Progress(
        BarColumn(
            bar_width=None,
            style="grey23",
            complete_style="red",
            finished_style="bold dark_red",
        ),
        console=console,
        expand=True,
    )

    blank = "_" * len(word)
    max_errors = 7
    errors = 0
    task = progress.add_task("Danger", total=max_errors)

    while "_" in blank and errors < max_errors:
        console.clear()

        word_text = Align.center(Text(" ".join(blank), style="bold cyan"))
        spacer1 = Text("")  # Platz für "Your guess: "
        spacer2 = Text("")  # Zusätzliche Sicherheits-Leerzeile über dem Balken

        ui = Align(
            Group(word_text, spacer1, spacer2, progress),
            align="center",
            vertical="bottom",
            height=console.height,
        )
        console.print(ui, end="")

        # Relativ vom unteren Rand 2 Zeilen nach oben springen (auf spacer1)
        prompt = "Your guess: "
        start_spalte = (console.width - len(prompt)) // 2
        print(f"\033[2A\033[{start_spalte}G{prompt}", end="", flush=True)

        guess = input().lower().strip()

        if guess in word and len(guess) == 1:
            new_blank = ""
            for i in range(len(word)):
                if word[i] == guess:
                    new_blank += guess
                else:
                    new_blank += blank[i]
            blank = new_blank
        else:
            errors += 1
            progress.update(task, advance=1)

    console.clear()
    if "_" not in blank:
        end_text = Align.center(
            Text(f"You found the word: {word}!", style="bold green")
        )
    else:
        end_text = Align.center(
            Text(f"Game Over! The word was: {word}", style="bold red")
        )

    console.print(
        Align(
            Group(end_text, Text(""), progress),
            align="center",
            vertical="bottom",
            height=console.height,
        ),
        end="",
    )


def api_call():
    URL = "https://randomapi.dev/api/words"
    request = requests.get(URL)
    response = request.json()
    return response["data"][0]["word"]


run()
