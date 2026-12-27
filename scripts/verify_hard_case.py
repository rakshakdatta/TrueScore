"""Verify the challenge reference without any model or network requests."""
from fractions import Fraction
from itertools import permutations


def verify():
    digit_total = digit_good = 0
    for digits in permutations(range(10),5):
        if digits[0]==0:
            continue
        digit_total += 1
        digit_good += digits[-1] in (0,5) and sum(digits)%3==0
    integers = [number for number in range(10000,100000) if len(set(str(number)))==5]
    numeric_good = sum(number%15==0 for number in integers)
    assert (digit_total,digit_good)==(len(integers),numeric_good)==(27216,1908)
    answer = str(Fraction(digit_good,digit_total))
    assert answer=="53/756"
    return {"total":digit_total,"qualifying":digit_good,"answer":answer,"verification":"digit permutations and independent integer enumeration"}


if __name__=="__main__":
    import json
    print(json.dumps(verify(),indent=2))
