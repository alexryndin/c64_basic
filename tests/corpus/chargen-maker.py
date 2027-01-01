"""baseconv.bas is a BASIC V2 listing among the author's Commander X16 demos."""
import games

NAME = "baseconv.bas"
games.SOURCES[NAME] = (
    "mobluse/chargen-maker/83966398cc1dd1ab0701efa2da83fb614aaa7688/baseconv.bas",
    "69fb2f37ab24ecb791eb7fc43e3faa8d61514082a3498401cce84c0e367c7fdd")


def scenario(question, result):
    def steps():
        yield games.Step("input", 10, question + "\r")
        yield games.Step("end", 220, at_line=True)
    for states in games.compare(NAME, steps):
        assert games.display(states[-1]).endswith(" " + result)


TESTS = [
    lambda: scenario("16,10,FFFF", "65535"),
    lambda: scenario("10,16,49152", "C000"),
    lambda: scenario("2,10,101010", "42"),
    lambda: scenario("10,2,255", "11111111"),
    # Line 150 uses ceil(log(A)/log(O)) as the digit count. At this
    # exact power it drops the leading 1 on the original BASIC V2.
    lambda: scenario("10,16,256", "00"),
]
