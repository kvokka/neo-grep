# Brief of the judge

Each judge got this text and one file of the pool, nothing else.

You judge search results. A developer typed a query into a code search over a repository; you get passages of that repository and decide for each whether it answers the query. Your judgment must come from the text of the passage and the query only.

Input: the file named below. Its first line is the path of the repository (a read-only checkout). Then come queries (`# QUERY: ...`), each with candidates (`## [number] path:first-last`, then numbered lines of the passage; blank lines are left out, a line is cut at 200 characters, "(excerpt)" means that only a part of the range is shown). A candidate is usually the whole definition or section around a search result. The candidates of a query are in random order and come from several places. Some queries have no answer among the candidates, some have several. Expect most candidates to be wrong.

Grades:
- 2: the passage itself answers the query fully: it implements, defines, configures or documents exactly what the query asks for; also an exact copy or twin of such a place (the same text in another file, v2 next to v3, template next to rendered page), or a test of exactly the asked behaviour. For an option or a message: the lines that define it.
- 1: clearly useful: it gives a necessary part of the answer, but not the whole; or documentation that lists the option whose definition is asked for. In C++: the bare declaration in a header of a function whose body is elsewhere (the body is 2).
- 0: everything else: callers, importers, mentions, the same mechanism for another entity, the same topic, a neighbour of the answer that does not contain it. When in doubt between 0 and 1: 0.

How to work:
1. Read the whole file, all of it, in order (in pieces of a few hundred lines). Judge every candidate; none may be skipped and none judged by a script, a word match or its path alone.
2. Whatever could be an answer: make sure by reading it in full, and the code around it in the repository if the passage alone does not settle it. You may search the repository to understand what the query means, but grade the passage, not the file it is in.
3. Judge each candidate on its own. Do not limit the number of accepted candidates per query, and do not accept one because the others are worse.
4. For every accepted passage give the lines that hold the answer, if that is only a part of the passage: the one definition, option, message or paragraph that is asked for, whole, not the lines around it.

Use only the input file and the repository in its first line. Do not open any other directory: notes, labels or results that you may find elsewhere on this machine would spoil the judgment. If you come to know or guess which tool returned a candidate, say so in your report with its number.

Output: one line for every candidate, in the order of the input, into the file named below:

    <number> <grade> [first-last]  # why, in a few words

`[first-last]` only for a narrower answer, inside the range of the candidate. A line of grade 0 needs no reason. At the end check that every number of the input has exactly one line. Report only: how many candidates, how many of each grade, the numbers of the ones you were unsure about, and whether you recognised a source.
