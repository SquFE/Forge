"""Enumerate forced three-ply wins using intersections of empty five-cell windows."""
from board import FULL,bits,threats,decode

def forks(a,b):
    wins,forcing=threats(a,b)
    if wins:return wins
    block=threats(b,a)[0]
    return sum(p for p in bits(forcing) if (not block or block==p)
               and threats(a|p,b)[0].bit_count()>=2)

def allowed(cells,side):
    stones=decode(cells)
    own,opp=stones[side-1],stones[2-side]
    wins=threats(own,opp)[0]
    if wins:return wins
    danger=threats(opp,own)[0]
    if danger:return danger
    win=forks(own,opp)
    if win:return win
    if forks(opp,own):
        return sum(p for p in bits(FULL^(own|opp)) if not forks(opp,own|p))
    return 0
