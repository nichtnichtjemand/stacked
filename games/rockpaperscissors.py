import random

rules = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


def run():
    rounds = int(input("How many rounds do you want to play? "))
    score = [0, 0]

    while rounds != 0:
        choice = input("What's your choice? (Rock, Paper, Scissors) ").lower()
        if choice not in rules:
            print("That's not a valid choice!")
            continue
        computer = random.choice(["rock", "paper", "scissors"])
        print(f"Computer chose: {computer}")

        if rules[choice] == computer:
            print("You won this round!")
            score[0] += 1
        elif rules[computer] == choice:
            print("Computer won this round!")
            score[1] += 1
        else:
            print("Nobody won this round!")

        rounds -= 1

    print(f"Game finished!\nFinal Score:\nYou: {score[0]}, Computer: {score[1]}")
