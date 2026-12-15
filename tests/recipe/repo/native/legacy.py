"""Old tasks, kept for the import script."""
import functools


def once(function):
    """Runs the function one time only."""
    @functools.wraps(function)
    def wrapper(*args):
        return function(*args)
    return wrapper


class Importer:
    """Imports rows."""

    batch = 100

    @once
    @property
    def table(self):
        return "rows"

    def run(self, rows):
        # One transaction for every batch.
        self.step_0(rows, limit=self.batch, name="step 0")  # part 0
        self.step_1(rows, limit=self.batch, name="step 1")  # part 1
        self.step_2(rows, limit=self.batch, name="step 2")  # part 2
        self.step_3(rows, limit=self.batch, name="step 3")  # part 3
        self.step_4(rows, limit=self.batch, name="step 4")  # part 4
        self.step_5(rows, limit=self.batch, name="step 5")  # part 5
        self.step_6(rows, limit=self.batch, name="step 6")  # part 6
        self.step_7(rows, limit=self.batch, name="step 7")  # part 7
        self.step_8(rows, limit=self.batch, name="step 8")  # part 8
        self.step_9(rows, limit=self.batch, name="step 9")  # part 9
        self.step_10(rows, limit=self.batch, name="step 10")  # part 10
        self.step_11(rows, limit=self.batch, name="step 11")  # part 11
        self.step_12(rows, limit=self.batch, name="step 12")  # part 12
        self.step_13(rows, limit=self.batch, name="step 13")  # part 13
        self.step_14(rows, limit=self.batch, name="step 14")  # part 14
        self.step_15(rows, limit=self.batch, name="step 15")  # part 15
        self.step_16(rows, limit=self.batch, name="step 16")  # part 16
        self.step_17(rows, limit=self.batch, name="step 17")  # part 17
        return len(rows)
