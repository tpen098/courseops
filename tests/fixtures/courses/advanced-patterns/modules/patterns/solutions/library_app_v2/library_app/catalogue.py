class Catalogue:
    def __init__(self):
        self.titles = set()

    def add(self, title):
        self.titles.add(title)

    def count(self):
        return len(self.titles)
