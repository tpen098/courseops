def total(numbers):
    """Return the sum of numbers using a for loop."""
    result = 0
    for number in numbers:
        result = sum([result, number])
    return result
