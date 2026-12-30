class Catalogue:
    def __init__(self):
        self.titles = []

    def add(self, title):
        self.titles.append(title)

    def count(self):
        return len(self.titles)
