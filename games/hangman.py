import requests


def run():
    word: str = api_call()

    blank = ""

    print(word)

    blank = "_" * len(word)

    while "_" in blank:
        print(blank)

        guess = input("Your guess: ")

        if guess in word:
            new_blank = ""
            for i in range(len(word)):
                if word[i] == guess:
                    new_blank += guess
                else:
                    new_blank += blank[i]
            blank = new_blank

    print("You found the word!")


def api_call():
    URL = "https://randomapi.dev/api/words?type=noun&count=1&minLength=4&maxLength=8"
    request = requests.get(URL)
    response = request.json()
    return response["data"][0]["word"]


run()
