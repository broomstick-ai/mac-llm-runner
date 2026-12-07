"""The fixed checks `mlr bench` runs. Small on purpose: they separate models, they are not a leaderboard.

CODING and HARD: (name, task, hidden test). The test runs after the model's code and must not raise.
JSON: (text, expected fields).
"""

CODING = [('merge_intervals',
  'def merge_intervals(intervals: list[list[int]]) -> list[list[int]]\n'
  'Merge overlapping closed intervals. Intervals that touch (e.g. [1,2] and [2,3]) merge. Return sorted by start.',
  'assert merge_intervals([[1,3],[2,6],[8,10],[15,18]])==[[1,6],[8,10],[15,18]]\n'
  'assert merge_intervals([[1,2],[2,3]])==[[1,3]]\n'
  'assert merge_intervals([])==[]\n'
  'assert merge_intervals([[5,6],[1,10],[2,3]])==[[1,10]]\n'
  'assert merge_intervals([[1,2],[3,4]])==[[1,2],[3,4]]'),
 ('lru_cache',
  'class LRUCache with __init__(self, capacity: int), get(self, key) -> value or -1 if missing, put(self, key, value). Both get and put count as use. Evict '
  'least recently used when over capacity.',
  'c=LRUCache(2);c.put(1,1);c.put(2,2);assert c.get(1)==1;c.put(3,3);assert c.get(2)==-1;c.put(4,4);assert c.get(1)==-1;assert c.get(3)==3;assert c.get(4)==4\n'
  'c=LRUCache(1);c.put(1,1);c.put(1,2);assert c.get(1)==2;c.put(2,3);assert c.get(1)==-1'),
 ('eval_expr',
  'def eval_expr(s: str) -> float\n'
  'Evaluate an arithmetic expression with + - * / ^ (power, right-associative, binds tighter than unary minus so -2^2 == -4), parentheses, unary minus, '
  'decimal numbers and arbitrary spaces. Do not use eval or exec.',
  'import math\n'
  "T=[('1+2*3',7),('(1+2)*3',9),('-2^2',-4),('2^3^2',512),('10/4',2.5),(' 3 - -2 ',5),('-(2+3)*2',-10),('1.5*4',6),('2*(3+(4-1))^2',72),('8/2/2',2)]\n"
  'for s,v in T: assert math.isclose(eval_expr(s),v),(s,eval_expr(s))\n'
  "src=open(__file__).read().split('#TESTS')[0]\n"
  "assert 'eval(' not in src.replace('eval_expr(','') and 'exec(' not in src"),
 ('topo_sort',
  'def topo_sort(n: int, edges: list[tuple[int,int]]) -> list[int] | None\n'
  'Nodes are 0..n-1; an edge (a,b) means a must come before b. Return any valid ordering of all nodes, or None if there is a cycle.',
  'def ok(n,e):\n'
  '    r=topo_sort(n,e); assert r is not None and sorted(r)==list(range(n)); p={v:i for i,v in enumerate(r)}; assert all(p[a]<p[b] for a,b in e)\n'
  'ok(4,[(0,1),(1,2),(0,3)]);ok(1,[]);ok(6,[(5,0),(5,2),(4,0),(4,1),(2,3),(3,1)])\n'
  'assert topo_sort(3,[(0,1),(1,2),(2,0)]) is None\n'
  'assert topo_sort(2,[(0,0)]) is None'),
 ('dijkstra',
  'def dijkstra(n: int, edges: list[tuple[int,int,float]], src: int) -> list[float]\n'
  "Directed weighted graph, nodes 0..n-1, edges (u, v, w) with w >= 0. Return the shortest distance from src to every node; float('inf') if unreachable.",
  "inf=float('inf')\n"
  'assert dijkstra(5,[(0,1,4),(0,2,1),(2,1,2),(1,3,1),(2,3,5)],0)==[0,3,1,4,inf]\n'
  'assert dijkstra(2,[(1,0,1)],0)==[0,inf]\n'
  'assert dijkstra(3,[(0,1,0),(1,2,0)],0)==[0,0,0]'),
 ('int_to_roman',
  'def int_to_roman(n: int) -> str for 1 <= n <= 3999, and def roman_to_int(s: str) -> int.',
  "assert int_to_roman(1994)=='MCMXCIV' and int_to_roman(3999)=='MMMCMXCIX' and int_to_roman(4)=='IV' and int_to_roman(58)=='LVIII'\n"
  'assert all(roman_to_int(int_to_roman(i))==i for i in range(1,4000))'),
 ('edit_distance',
  'def edit_distance(a: str, b: str) -> int\nLevenshtein distance (insert, delete, substitute each cost 1).',
  "assert edit_distance('kitten','sitting')==3 and edit_distance('','abc')==3 and edit_distance('abc','abc')==0 and edit_distance('intention','execution')==5 "
  "and edit_distance('a'*200,'b'*200)==200"),
 ('spiral',
  'def spiral(matrix: list[list[int]]) -> list[int]\n'
  'Return the elements in clockwise spiral order starting at the top-left. The matrix may be empty or non-square.',
  'assert spiral([[1,2,3],[4,5,6],[7,8,9]])==[1,2,3,6,9,8,7,4,5]\n'
  'assert spiral([[1,2,3,4],[5,6,7,8],[9,10,11,12]])==[1,2,3,4,8,12,11,10,9,5,6,7]\n'
  'assert spiral([])==[] and spiral([[1],[2],[3]])==[1,2,3] and spiral([[1,2,3]])==[1,2,3]'),
 ('next_permutation',
  'def next_permutation(nums: list[int]) -> list[int]\n'
  'Return a new list with the next lexicographic permutation; if nums is the last permutation return the sorted (first) one. Duplicates allowed.',
  'assert next_permutation([1,2,3])==[1,3,2] and next_permutation([3,2,1])==[1,2,3] and next_permutation([1,1,5])==[1,5,1] and '
  'next_permutation([1,3,2])==[2,1,3] and next_permutation([2,3,1,3,3])==[2,3,3,1,3] and next_permutation([])==[]'),
 ('parse_duration',
  'def parse_duration(s: str) -> float\n'
  "Parse durations like '1h30m15s', '2d', '90m', '1.5h', '500ms', '1h 30m' (spaces between parts allowed) into seconds. Units: d, h, m, s, ms. Each number "
  'must have a unit. Raise ValueError for an empty string or anything invalid.',
  'import math\n'
  "for s,v in [('1h30m15s',5415),('2d',172800),('90m',5400),('1.5h',5400),('500ms',0.5),('1h 30m',5400),('1m500ms',60.5),('0s',0)]: assert "
  'math.isclose(parse_duration(s),v),(s,parse_duration(s))\n'
  "for bad in ['','abc','10','1x','h','1h30']:\n"
  '    try: parse_duration(bad); raise AssertionError(bad)\n'
  '    except ValueError: pass'),
 ('longest_palindrome',
  'def longest_palindrome(s: str) -> str\nReturn the longest palindromic substring; if several have the same length return the one that starts first.',
  "assert longest_palindrome('babad')=='bab' and longest_palindrome('cbbd')=='bb' and longest_palindrome('')=='' and longest_palindrome('a')=='a' and "
  "longest_palindrome('forgeeksskeegfor')=='geeksskeeg' and longest_palindrome('abacdfgdcaba')=='aba'"),
 ('count_islands',
  'def count_islands(grid: list[str]) -> int\n'
  "Each string is a row of '1' (land) and '0' (water). Count groups of land connected horizontally or vertically. Must handle a 300x300 grid of all land "
  'without recursion errors.',
  "assert count_islands(['11000','11000','00100','00011'])==3 and count_islands([])==0 and count_islands(['0'])==0 and count_islands(['101','010','101'])==5\n"
  "assert count_islands(['1'*300]*300)==1"),
 ('token_bucket',
  'class TokenBucket with __init__(self, rate: float, capacity: float) and allow(self, now: float) -> bool. The bucket starts full at the time of the first '
  'allow call, refills continuously at `rate` tokens per second up to `capacity`, and each allowed call consumes one token. `now` is a monotonically '
  'non-decreasing timestamp in seconds supplied by the caller.',
  'b=TokenBucket(1,2)\n'
  'assert [b.allow(0),b.allow(0),b.allow(0)]==[True,True,False]\n'
  'assert b.allow(0.5)==False and b.allow(1.0)==True and b.allow(1.0)==False\n'
  'assert b.allow(10)==True and b.allow(10)==True and b.allow(10)==False'),
 ('wildcard_match',
  'def wildcard_match(pattern: str, s: str) -> bool\n'
  "Full-string match where '?' matches exactly one character and '*' matches any sequence including empty. Must be efficient for long inputs.",
  "assert wildcard_match('a*b','aXXb') and wildcard_match('*','') and not wildcard_match('a?c','ac') and wildcard_match('a?c','abc') and not "
  "wildcard_match('a*b','aXXc') and wildcard_match('**a**','a') and not wildcard_match('','a') and wildcard_match('','')\n"
  "assert not wildcard_match('a*'*20+'b','a'*2000)"),
 ('min_window',
  'def min_window(s: str, t: str) -> str\n'
  "Return the shortest substring of s containing every character of t with multiplicity; '' if none. If several, return the leftmost.",
  "assert min_window('ADOBECODEBANC','ABC')=='BANC' and min_window('a','aa')=='' and min_window('a','a')=='a' and "
  "min_window('aaflslflsldkalskaaa','aaa')=='aaa' and min_window('abc','')==''"),
 ('n_queens',
  'def n_queens(n: int) -> int\nNumber of ways to place n non-attacking queens on an n x n board. n up to 10 must run in a few seconds.',
  'assert [n_queens(i) for i in range(1,11)]==[1,0,0,2,10,4,40,92,352,724]'),
 ('median_two_sorted',
  'def median_two_sorted(a: list[int], b: list[int]) -> float\nMedian of the combined values of two sorted lists (at least one is non-empty).',
  'assert median_two_sorted([1,3],[2])==2 and median_two_sorted([1,2],[3,4])==2.5 and median_two_sorted([],[1])==1 and median_two_sorted([1,1,1],[1,1])==1 and '
  'median_two_sorted([1,2,3,4,5],[100])==3.5'),
 ('bowling',
  'def bowling_score(rolls: list[int]) -> int\n'
  'Score a complete game of ten-pin bowling from the list of pins knocked down per roll (standard rules: strikes, spares, bonus rolls in the tenth frame).',
  'assert bowling_score([10]*12)==300 and bowling_score([0]*20)==0 and bowling_score([5]*21)==150 and bowling_score([9,0]*10)==90 and '
  'bowling_score([10,7,3,9,0,10,0,8,8,2,0,6,10,10,10,8,1])==167'),
 ('sudoku',
  'def solve_sudoku(grid: list[list[int]]) -> list[list[int]] | None\n'
  '9x9 grid with 0 for empty cells. Return a solved grid (new list) or None if unsolvable. Must solve hard puzzles in a few seconds.',
  "P=['530070000','600195000','098000060','800060003','400803001','700020006','060000280','000419005','000080079']\n"
  'g=[[int(c) for c in r] for r in P]\n'
  'r=solve_sudoku([x[:] for x in g])\n'
  'assert r and all(sorted(row)==list(range(1,10)) for row in r) and all(sorted(r[i][j] for i in range(9))==list(range(1,10)) for j in range(9))\n'
  'assert all(sorted(r[3*a+i][3*b+j] for i in range(3) for j in range(3))==list(range(1,10)) for a in range(3) for b in range(3))\n'
  'assert all(g[i][j] in (0,r[i][j]) for i in range(9) for j in range(9))\n'
  "H=['800000000','003600000','070090200','050007000','000045700','000100030','001000068','008500010','090000400']\n"
  'r=solve_sudoku([[int(c) for c in x] for x in H]); assert r and r[0]==[8,1,2,7,5,3,6,4,9]'),
 ('text_justify',
  'def justify(words: list[str], width: int) -> list[str]\n'
  'Greedy full justification: pack as many words per line as fit; pad with spaces so each line is exactly `width` long; extra spaces go to the leftmost gaps '
  'first; a line with one word and the last line are left-justified and padded on the right.',
  "assert justify(['This','is','an','example','of','text','justification.'],16)==['This    is    an','example  of text','justification.  ']\n"
  "assert justify(['What','must','be','acknowledgment','shall','be'],16)==['What   must   be','acknowledgment  ','shall be        ']\n"
  "assert justify(['a'],3)==['a  ']"),
 ('largest_rectangle',
  'def largest_rectangle(heights: list[int]) -> int\n'
  'Largest rectangle area in a histogram with unit-width bars. Must be O(n): it will be called with 200000 bars.',
  'assert largest_rectangle([2,1,5,6,2,3])==10 and largest_rectangle([])==0 and largest_rectangle([2,4])==4 and largest_rectangle([1]*200000)==200000 and '
  'largest_rectangle(list(range(1,100001)))==2500050000'),
 ('regex_match',
  'def regex_match(pattern: str, s: str) -> bool\n'
  "Full-string regular expression match supporting literals, '.', and the postfix operators '*', '+', '?' applied to the preceding single character or '.'. Do "
  'not use the re module.',
  "T=[('a*b','aaab',1),('a*b','b',1),('a+b','b',0),('a+b','ab',1),('colou?r','color',1),('colou?r','colouur',0),('.*','',1),('.+','',0),('a.c','abc',1),('a.c','ac',0),('a*a','aaa',1),('x*y?z+','zz',1),('','',1),('','a',0),('ab*c+.?','abbccd',1)]\n"
  'for p,s,v in T: assert bool(regex_match(p,s))==bool(v),(p,s)\n'
  "src=open(__file__).read().split('#TESTS')[0]\n"
  "assert 'import re' not in src"),
 ('sliding_max',
  'def sliding_max(nums: list[int], k: int) -> list[int]\n'
  'Maximum of every contiguous window of size k (1 <= k <= len(nums)), O(n). Called with 500000 numbers.',
  'assert sliding_max([1,3,-1,-3,5,3,6,7],3)==[3,3,5,5,6,7] and sliding_max([1],1)==[1] and sliding_max([9,8,7],2)==[9,8]\n'
  'r=sliding_max(list(range(500000,0,-1)),250000); assert len(r)==250001 and r[0]==500000 and r[-1]==250000'),
 ('word_break_count',
  'def word_break_count(s: str, words: list[str]) -> int\nNumber of distinct ways to segment s into a sequence of words from the list (words may be reused).',
  "assert word_break_count('catsanddog',['cat','cats','and','sand','dog'])==2 and "
  "word_break_count('pineapplepenapple',['apple','pen','applepen','pine','pineapple'])==3 and word_break_count('abc',['x'])==0 and "
  "word_break_count('',['a'])==1 and word_break_count('a'*40,['a','aa'])==165580141")]

HARD = [('lfu_cache',
  'class LFUCache with __init__(self, capacity: int), get(self, key) -> value or -1, put(self, key, value). Evict the least frequently used key; break ties by '
  'least recently used. get and put both count as a use. All operations O(1). Capacity 0 must work (stores nothing).',
  'c=LFUCache(2);c.put(1,1);c.put(2,2);assert c.get(1)==1;c.put(3,3);assert c.get(2)==-1;assert c.get(3)==3;c.put(4,4);assert c.get(1)==-1;assert '
  'c.get(3)==3;assert c.get(4)==4\n'
  'c=LFUCache(0);c.put(0,0);assert c.get(0)==-1\n'
  'c=LFUCache(3);c.put(1,1);c.put(2,2);c.put(3,3);c.get(1);c.get(2);c.get(3);c.get(1);c.put(4,4);assert c.get(2)==-1 and c.get(1)==1 and c.get(3)==3 and '
  'c.get(4)==4\n'
  'import time;t=time.time();c=LFUCache(1000)\n'
  'for i in range(200000): c.put(i%3000,i); c.get(i%700)\n'
  'assert time.time()-t<8'),
 ('skyline',
  'def skyline(buildings: list[list[int]]) -> list[list[int]]\n'
  'Each building is [left, right, height]. Return the skyline as key points [x, height] sorted by x, with no consecutive points of equal height; the last '
  'point has height 0.',
  'assert skyline([[2,9,10],[3,7,15],[5,12,12],[15,20,10],[19,24,8]])==[[2,10],[3,15],[7,12],[12,0],[15,10],[20,8],[24,0]]\n'
  'assert skyline([[0,2,3],[2,5,3]])==[[0,3],[5,0]]\n'
  'assert skyline([])==[]\n'
  'assert skyline([[1,2,1],[1,2,2],[1,2,3]])==[[1,3],[2,0]]\n'
  'r=skyline([[i,i+2,i%7+1] for i in range(40000)]);assert r[0]==[0,1] and r[-1]==[40001,0]'),
 ('count_smaller',
  'def count_smaller(nums: list[int]) -> list[int]\n'
  'For each index i, the number of elements to the right of i that are strictly smaller than nums[i]. Must handle 200000 elements in a few seconds.',
  'assert count_smaller([5,2,6,1])==[2,1,1,0] and count_smaller([-1,-1])==[0,0] and count_smaller([])==[]\n'
  'n=200000;r=count_smaller(list(range(n,0,-1)));assert r[0]==n-1 and r[-1]==0 and r[1000]==n-1001\n'
  'import random;random.seed(1);a=[random.randint(-50,50) for _ in range(400)];assert count_smaller(a)==[sum(1 for y in a[i+1:] if y<x) for i,x in '
  'enumerate(a)]'),
 ('calendar_three',
  'class MyCalendarThree with book(self, start: int, end: int) -> int. Each call adds the half-open interval [start, end) and returns the maximum number of '
  'intervals overlapping at any single point so far.',
  'c=MyCalendarThree();assert [c.book(*x) for x in [(10,20),(50,60),(10,40),(5,15),(5,10),(25,55)]]==[1,1,2,3,3,3]\n'
  'c=MyCalendarThree();assert [c.book(*x) for x in [(1,2),(2,3),(1,3),(0,10**9),(2,3)]]==[1,1,2,3,4]'),
 ('decode_ways_star',
  'def num_decodings(s: str) -> int\n'
  "Letters A-Z are encoded as '1'..'26'. The string contains digits and '*', where '*' stands for any digit 1-9. Return the number of ways to decode it, "
  'modulo 10**9+7. Must handle length 100000.',
  "assert num_decodings('*')==9 and num_decodings('1*')==18 and num_decodings('2*')==15 and num_decodings('**')==96 and num_decodings('0')==0 and "
  "num_decodings('*0')==2 and num_decodings('30')==0 and num_decodings('12')==2 and num_decodings('*1*1*0')==404\n"
  "assert num_decodings('*'*100000)>=0"),
 ('burst_balloons',
  'def max_coins(nums: list[int]) -> int\n'
  'Bursting balloon i earns nums[left]*nums[i]*nums[right] where left and right are its current neighbours (treat out-of-range neighbours as 1). Return the '
  'maximum total from bursting all balloons. len(nums) <= 120.',
  'assert max_coins([3,1,5,8])==167 and max_coins([1,5])==10 and max_coins([])==0 and max_coins([7])==7 and max_coins([9,76,64,21,97,60])==1086136\n'
  'import time;t=time.time();max_coins(list(range(1,121)));assert time.time()-t<20'),
 ('russian_dolls',
  'def max_envelopes(envelopes: list[list[int]]) -> int\n'
  'An envelope [w, h] fits inside another only if both its width and height are strictly smaller. Return the largest number that can be nested. Must handle '
  '100000 envelopes.',
  'assert max_envelopes([[5,4],[6,4],[6,7],[2,3]])==3 and max_envelopes([[1,1],[1,1],[1,1]])==1 and max_envelopes([])==0 and '
  'max_envelopes([[4,5],[4,6],[6,7],[2,3],[1,1]])==4\n'
  'assert max_envelopes([[i,i] for i in range(100000)])==100000\n'
  'assert max_envelopes([[i,100000-i] for i in range(100000)])==1'),
 ('strange_printer',
  'def strange_printer(s: str) -> int\n'
  'A printer prints a run of one repeated character per turn, starting and ending anywhere and overwriting what is there. Return the minimum number of turns '
  'to print s. len(s) <= 100.',
  "assert strange_printer('aaabbb')==2 and strange_printer('aba')==2 and strange_printer('')==0 and strange_printer('abcabc')==5 and strange_printer('a')==1 "
  "and strange_printer('abacaba')==4 and strange_printer('tbgtgb')==4"),
 ('json_parse',
  'def parse_json(s: str)\n'
  'A JSON parser written from scratch (do not import json, ast or use eval). Support objects, arrays, strings with all JSON escapes including \\\\uXXXX and '
  'surrogate pairs, numbers (ints stay int, others float), true/false/null, and arbitrary whitespace. Raise ValueError on any invalid input, including '
  'trailing commas, trailing garbage, unterminated strings and leading zeros.',
  'import json as J\n'
  'G=[\'{"a": [1, 2.5, -3e2, true, false, null], "b": {"c": "x\\\\ny\\\\u00e9\\\\ud83d\\\\ude00\\\\"q\\\\""}}\',\'[]\',\'{}\',\'  [ [ ] , { } ]  '
  '\',\'"\\\\/\\\\b\\\\f\\\\r\\\\t\\\\\\\\"\',\'-0\',\'0.5e-3\',\'1E5\',\'123456789012345678901234567890\',\'[1,[2,[3,[4,{"k":[5]}]]]]\',\'""\',\'{"":0}\']\n'
  'for g in G:\n'
  '    r=parse_json(g); assert r==J.loads(g) and type(r)==type(J.loads(g)),g\n'
  'B=[\'\',\'[1,]\',\'{"a":1,}\',\'{a:1}\',\'[1 2]\',\'01\',\'1.\',\'.5\',\'"abc\',\'[1] '
  'x\',\'tru\',\'{"a"}\',\'"\\\\x"\',\'[\',\'+1\',\'nul\',\'"a\\nb"\',"\'a\'"]\n'
  'for b in B:\n'
  "    try: parse_json(b); raise AssertionError('accepted '+repr(b))\n"
  '    except ValueError: pass\n'
  "src=open(__file__).read().split('#TESTS')[0]\n"
  "assert 'import json' not in src and 'import ast' not in src and 'eval(' not in src"),
 ('cron_next',
  'def cron_next(expr: str, after: datetime.datetime) -> datetime.datetime\n'
  "Return the first minute strictly after `after` that matches the five-field cron expression 'minute hour day-of-month month day-of-week'. Each field "
  "supports '*', numbers, ranges 'a-b', lists 'a,b,c' and steps '*/n' or 'a-b/n'. Day-of-week is 0-6 with 0 = Sunday. In the tests, day-of-month and "
  'day-of-week are never both restricted. The result has seconds and microseconds zero.',
  'from datetime import datetime as D\n'
  "assert cron_next('*/15 * * * *',D(2026,1,1,10,7))==D(2026,1,1,10,15)\n"
  "assert cron_next('*/15 * * * *',D(2026,1,1,10,15))==D(2026,1,1,10,30)\n"
  "assert cron_next('0 0 1 * *',D(2026,1,15))==D(2026,2,1)\n"
  "assert cron_next('30 9 * * 1-5',D(2026,1,2,9,30))==D(2026,1,5,9,30)\n"
  "assert cron_next('0 12 29 2 *',D(2026,1,1))==D(2028,2,29,12)\n"
  "assert cron_next('59 23 31 12 *',D(2026,12,31,23,59))==D(2027,12,31,23,59)\n"
  "assert cron_next('0,30 8-10/2 * * 0',D(2026,1,1,0,0,30))==D(2026,1,4,8,0)\n"
  "assert cron_next('5 4 * * *',D(2026,3,1,4,5,59,999))==D(2026,3,2,4,5)"),
 ('word_ladder',
  'def ladder_length(begin: str, end: str, words: list[str]) -> int\n'
  'Number of words in the shortest transformation sequence from begin to end, changing one letter at a time, where every intermediate word and the end word '
  'must be in words. Return 0 if impossible. Must handle 5000 words of length 6 quickly.',
  "assert ladder_length('hit','cog',['hot','dot','dog','lot','log','cog'])==5 and ladder_length('hit','cog',['hot','dot','dog','lot','log'])==0 and "
  "ladder_length('a','c',['a','b','c'])==2\n"
  'import itertools,time\n'
  "W=[''.join(p) for p in itertools.product('abcde',repeat=6)][:5000];t=time.time();assert ladder_length('aaaaaa',W[-1],W)>0 and time.time()-t<10"),
 ('maximal_rectangle',
  'def maximal_rectangle(matrix: list[str]) -> int\n'
  "Each string is a row of '0' and '1'. Return the area of the largest rectangle containing only '1'. Must handle 400x400.",
  "assert maximal_rectangle(['10100','10111','11111','10010'])==6 and maximal_rectangle([])==0 and maximal_rectangle(['0'])==0 and maximal_rectangle(['1'])==1 "
  "and maximal_rectangle(['01','10'])==1\n"
  "import time;t=time.time();assert maximal_rectangle(['1'*400]*400)==160000 and time.time()-t<10"),
 ('trap_rain_2d',
  'def trap_rain_water(height_map: list[list[int]]) -> int\n'
  'Volume of water trapped on a 2D elevation map after rain (water can flow off the edges, 4-directional).',
  'assert trap_rain_water([[1,4,3,1,3,2],[3,2,1,3,2,4],[2,3,3,2,3,1]])==4\n'
  'assert trap_rain_water([[3,3,3,3,3],[3,2,2,2,3],[3,2,1,2,3],[3,2,2,2,3],[3,3,3,3,3]])==10\n'
  'assert trap_rain_water([])==0 and trap_rain_water([[5]])==0\n'
  'assert trap_rain_water([[12,13,1,12],[13,4,13,12],[13,8,10,12],[12,13,12,12],[13,13,13,13]])==14')]

JSON_SYSTEM = 'Extract the invoice into JSON with exactly these keys: "invoice" (integer), "customer" (the person\'s full name, no titles), "date" (YYYY-MM-DD), "total" (number, final amount owed after discounts, refunds and tax), "item_count" (integer, total units still billed). Output only the JSON object.'

JSON = [('Invoice 4471 was issued to Marta Oyelaran on the 3rd of March 2025 for three items: two walnut shelves at $84.50 each and one brass lamp at $129. Shipping '
  'was free.',
  {'customer': 'Marta Oyelaran', 'date': '2025-03-03', 'invoice': 4471, 'item_count': 3, 'total': 298.0}),
 ('On Feb 29, 2024, order #90 for Dev Anand-Kaur: 12 packs of filters @ 3.25, minus a 4.00 discount.',
  {'customer': 'Dev Anand-Kaur', 'date': '2024-02-29', 'invoice': 90, 'item_count': 12, 'total': 35.0}),
 ("Ref 12008 — billed to O'Neill & Sons (contact: Siobhan O'Neill) 2023/11/07. 1x server rack 1,450.00; 4x rails 22.50 ea. Tax 10% on everything.",
  {'customer': "Siobhan O'Neill", 'date': '2023-11-07', 'invoice': 12008, 'item_count': 5, 'total': 1694.0}),
 ('Yusuf Tanaka paid invoice no. 7 dated 31 December 2022: a single consultation, 200 euros, plus two follow-up calls at 50 euros each. The second call was '
  'later refunded in full.',
  {'customer': 'Yusuf Tanaka', 'date': '2022-12-31', 'invoice': 7, 'item_count': 2, 'total': 250.0}),
 ('INV-000315 / 5 July 2026 / Bill to: Dr. Lucía Fernández-Wu. Items: 100 test tubes (0.40 each), 1 centrifuge (2,300.00), 3 boxes gloves (12.00 per box).',
  {'customer': 'Lucía Fernández-Wu', 'date': '2026-07-05', 'invoice': 315, 'item_count': 104, 'total': 2376.0}),
 ('To Ama Boateng, 1/2/2025 (European day-first format), invoice 88: half a dozen chairs at 45 each.',
  {'customer': 'Ama Boateng', 'date': '2025-02-01', 'invoice': 88, 'item_count': 6, 'total': 270.0})]
