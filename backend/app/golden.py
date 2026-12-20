"""Golden answers for judge consistency checks.

Each case is a sample spoken answer with the score range a fair rubric
judge should give it. Strong answers state a problem, explain a mechanism,
and cite a concrete number/example; weak answers are vague, tool-name
dropping, or rambling. The check in scripts/check_judge.py scores these
through the real judge prompt (live, when a Groq key is present) or a
deterministic stub (CI, no network, no key) and verifies every score lands
in its expected range — proof the judge is calibrated, not random.
"""

# expected: {rubric_key: (min, max)} on the 1-5 scale
GOLDEN_ANSWERS = [
    {
        "id": "project-strong",
        "mode_label": "Project deep-dive",
        "question": "Explain your project. What problem does it solve, and how did you build it?",
        "answer": (
            "The problem is students practise interviews silently, but real "
            "interviews are spoken. I built a voice coach: the browser records "
            "the answer, a FastAPI backend sends it to Whisper for transcription, "
            "then an LLM scores it against a fixed rubric and asks a follow-up "
            "based on the transcript. Sessions are stored in SQLite. In testing, "
            "the full loop takes about 4 seconds per answer, and 41 automated "
            "tests cover the session flow, so a malformed model reply falls back "
            "to labelled feedback instead of crashing."
        ),
        "expected": {
            "structure": (4, 5), "technical_depth": (4, 5),
            "clarity": (4, 5), "examples": (3, 5),
        },
    },
    {
        "id": "project-weak",
        "mode_label": "Project deep-dive",
        "question": "Explain your project. What problem does it solve, and how did you build it?",
        "answer": (
            "Um, so basically I made a project with AI and stuff. It uses Python "
            "and some APIs, like, machine learning things. It is a good project, "
            "you know, it does the interview thing. I learned a lot from it."
        ),
        "expected": {
            "structure": (1, 2), "technical_depth": (1, 2),
            "clarity": (1, 3), "examples": (1, 2),
        },
    },
    {
        "id": "project-mid",
        "mode_label": "Project deep-dive",
        "question": "What was the hardest bug in your project, and how did you debug it?",
        "answer": (
            "The hardest bug was transcription failing silently. I checked the "
            "backend logs first and saw the API key was not being loaded from "
            "the environment file. I fixed the startup command to pass the env "
            "file explicitly and added a startup check that prints a clear error "
            "if the key is missing. After that it worked."
        ),
        "expected": {
            "structure": (3, 5), "technical_depth": (3, 4),
            "clarity": (3, 5), "examples": (2, 4),
        },
    },
    {
        "id": "hr-strong",
        "mode_label": "HR round",
        "question": "Tell me about a time you faced a conflict in a team. How did you handle it?",
        "answer": (
            "During our college fest content team, two members disagreed on the "
            "design direction two days before the deadline. I split the work so "
            "each prototyped one version in an evening, then we compared them "
            "against the actual requirement — readability at a distance — and "
            "picked the clearer one. We shipped on time, and I learned to turn "
            "opinions into small experiments instead of arguments."
        ),
        "expected": {
            "structure": (4, 5), "technical_depth": (3, 5),
            "clarity": (4, 5), "examples": (4, 5),
        },
    },
    {
        "id": "hr-weak",
        "mode_label": "HR round",
        "question": "What is your biggest weakness?",
        "answer": (
            "My weakness is I am a perfectionist, I work too hard sometimes. "
            "Also I am very dedicated. I don't really have weaknesses that "
            "affect work."
        ),
        "expected": {
            "structure": (1, 3), "technical_depth": (1, 2),
            "clarity": (2, 4), "examples": (1, 2),
        },
    },
    {
        "id": "dsa-strong",
        "mode_label": "DSA explanation",
        "question": "How would you find the first non-repeating character in a string?",
        "answer": (
            "I would do two passes. First pass, count frequencies in a hash map, "
            "which is O(n) time and O(k) space for k distinct characters. Second "
            "pass, scan the string in order and return the first character whose "
            "count is one. If none exists, return minus one. The edge cases are "
            "an empty string and all characters repeating. A single-pass queue "
            "approach also works but adds complexity for no asymptotic gain here."
        ),
        "expected": {
            "structure": (4, 5), "technical_depth": (4, 5),
            "clarity": (4, 5), "examples": (2, 4),
        },
    },
    {
        "id": "dsa-weak",
        "mode_label": "DSA explanation",
        "question": "How would you find the first non-repeating character in a string?",
        "answer": (
            "Um, I would loop through the string and for each character check "
            "all the other characters to see if it repeats. Something like "
            "nested loops. It should work for most cases I think."
        ),
        "expected": {
            "structure": (1, 3), "technical_depth": (1, 2),
            "clarity": (2, 3), "examples": (1, 2),
        },
    },
    {
        "id": "dsa-mid",
        "mode_label": "DSA explanation",
        "question": "What is the difference between BFS and DFS, and when would you use each?",
        "answer": (
            "BFS uses a queue and explores level by level, so it finds the "
            "shortest path in an unweighted graph. DFS uses a stack or recursion "
            "and goes deep first, which is better for things like cycle detection "
            "or exploring all paths. Both are O(V plus E). BFS uses more memory "
            "on wide graphs."
        ),
        "expected": {
            "structure": (3, 5), "technical_depth": (3, 5),
            "clarity": (3, 5), "examples": (2, 4),
        },
    },
]
