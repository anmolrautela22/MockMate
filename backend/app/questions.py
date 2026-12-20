"""Question bank as data. Add questions here; no logic changes needed.

Each mode needs at least 5 questions because a session asks 5.

Project deep-dive normally interviews the user about a project THEY add
(GitHub link or manual description -- see project.py and llm.py, which
generate questions grounded in that project). The generic project
questions below are the fallback when no project is added, so the flow
never blocks. HR and DSA questions are generic for any student.
"""

MODES = {
    "project": {
        "label": "Project deep-dive",
        "description": "Add your project, then defend it like an interviewer is probing it.",
        "questions": [
            "Explain your project. What problem does it solve, and how did you build it?",
            "Can you walk me through how your project works under the hood, step by step?",
            "Tell me about a time your project failed or behaved unexpectedly. How did you debug it?",
            "Which technical decision in your project are you least sure about, and how would you test it?",
            "How do you know your project actually works well \u2014 how exactly did you evaluate it?",
            "How would your project cope if ten thousand users showed up tomorrow?",
            "What was the hardest part of building your project, and how did you get past it?",
            "If you had one more month on your project, what would you build next and why?",
        ],
    },
    "hr": {
        "label": "HR round",
        "description": "The classic questions every placement interview asks.",
        "questions": [
            "Tell me about yourself \u2014 who are you, in about one minute?",
            "Why do you want this internship, and why should we pick you?",
            "Tell me about a time you worked in a team and something went wrong. What did you do?",
            "What is your biggest weakness, and what are you doing about it?",
            "Why are you interested in software and AI roles?",
            "Tell me about a time you had to learn something difficult quickly. How did you approach it?",
            "Where do you see yourself in three years?",
            "Do you have any questions for us?",
        ],
    },
    "dsa": {
        "label": "DSA explanation",
        "description": "Explain your thinking out loud, like a coding interview.",
        "questions": [
            "Explain how you would find two numbers in an array that add up to a target. What is the time complexity?",
            "How does binary search work, and when does it fail?",
            "What is the difference between a stack and a queue, and where would you use each?",
            "How would you detect a cycle in a linked list, step by step?",
            "What is a hash map, and why is lookup usually fast? When can it become slow?",
            "Explain recursion versus iteration. When would you pick one over the other?",
            "How would you find the kth largest element in an array, and what are two ways to do it?",
            "What does Big-O notation actually tell you, and what does it hide?",
        ],
    },
    "resume": {
        "label": "Resume round",
        "description": "Paste your resume and get interviewed on your actual projects, skills, and claims.",
        "questions": [
            "Walk me through the strongest project on your resume. What exactly did you build?",
            "Which skill on your resume are you most confident defending, and why?",
            "Tell me about a result or number on your resume. How was it measured?",
            "What is the hardest technical problem you mention on your resume, and how did you solve it?",
            "If I picked one line from your resume to challenge, which line would you least want me to pick, and why?",
            "How do your projects connect to the role you are applying for?",
            "What did you learn from the experience listed first on your resume?",
            "What would you improve on your resume if you had one more month?",
        ],
    },
    "faang_dsa": {
        "label": "Big-tech DSA style",
        "description": "Rigorous coding-interview thinking: clarify, optimise, prove complexity, handle edge cases.",
        "questions": [
            "Given an array of integers, explain how you would find the longest subarray with a given sum. Start with clarifying questions, then optimise — how would you approach it?",
            "How would you design a data structure supporting insert, delete, and get-random in average constant time?",
            "Explain how you would find the median of a stream of numbers arriving one by one?",
            "How would you detect whether a directed graph has a cycle, and how do you prove your method works?",
            "Given a binary tree, explain how you would find the lowest common ancestor of two nodes. What are the edge cases?",
            "How would you merge many sorted lists efficiently, and what is the total complexity?",
            "Explain how you would implement an LRU cache and justify every data-structure choice?",
            "How would you find all anagrams of a pattern inside a long string, and how does your complexity scale?",
        ],
    },
    "startup": {
        "label": "Startup style",
        "description": "Product sense, ownership, speed, and building with limited resources.",
        "questions": [
            "Tell me about something you built end to end. What did you ship first, and what did you deliberately leave out?",
            "If users said your product was useful but slow, how would you decide what to fix first?",
            "Describe a time you had to make a decision with incomplete information. What did you do?",
            "How would you validate a new feature idea in one week with almost no budget?",
            "Tell me about a time you disagreed with a teammate about what to build. How did it end?",
            "If you joined a five-person startup tomorrow, how would you make yourself useful in the first month?",
            "What metric would you watch to know whether your product is actually working?",
            "Tell me about a failure you owned completely. What changed afterwards?",
        ],
    },
    "service_hr": {
        "label": "Service-company HR style",
        "description": "Placement-style HR: background, relocation, teamwork, training, and commitment questions.",
        "questions": [
            "Introduce yourself, including your education, skills, and career goal?",
            "Why do you want to join a service-based IT company?",
            "Are you comfortable relocating and working in shifts or different locations if the project requires it?",
            "Tell me about a team project and your exact contribution to it?",
            "How do you handle pressure when deadlines and learning requirements come together?",
            "What are your strengths and one weakness you are actively improving?",
            "Are you willing to work on a technology or domain different from your preference?",
            "Where do you see yourself after three years in this company?",
        ],
    },
    "jd": {
        "label": "JD practice round",
        "description": "Practice for a specific job description: fit, required skills, and your gaps.",
        "questions": [
            "Why are you a fit for this exact role? Connect your projects to what the team needs?",
            "Which required skill in this job description is your strongest, and what proves it?",
            "The job asks for things you may not have done yet. How would you close that gap in your first month?",
            "Tell me about a project that matches what this team builds. What did you learn that transfers?",
            "If you joined this team tomorrow, what would you build or improve first, and why?",
            "How would you explain your most relevant project to the hiring manager in two minutes?",
            "What part of this job description excites you most, and what part worries you?",
            "Do you have questions about the role or the team?",
        ],
    },
    # Hidden from the round picker: the session mode behind "Practise
    # this" for question-bank categories that aren't interview rounds
    # (CS fundamentals, ML/AI). The chosen question is asked first, then
    # these generic technical-explanation questions follow.
    "practice": {
        "label": "Question practice",
        "description": "Practise a single bank question out loud.",
        "hidden": True,
        "questions": [
            "Explain that concept again, but as if I were a smart first-year student?",
            "What is a common misconception about this topic, and why is it wrong?",
            "Where does this concept show up in a real project you have built?",
            "What are the trade-offs or limits of the approach you described?",
            "How would you test or measure whether your understanding is correct in practice?",
            "What follow-up question would a tough interviewer ask you on this topic, and how would you answer it?",
            "Can you give a concrete example with numbers to back up your explanation?",
            "How does this topic connect to something else you have studied recently?",
        ],
    },
}

QUESTIONS_PER_SESSION = 5


def pick_questions(mode: str, offset: int = 0) -> list[str]:
    """Pick 5 questions, rotating the starting point so repeat sessions vary."""
    bank = MODES[mode]["questions"]
    start = offset % len(bank)
    rotated = bank[start:] + bank[:start]
    return rotated[:QUESTIONS_PER_SESSION]


def generic_project_questions(project_name: str) -> list[str]:
    """Fallback deep-dive questions parameterised with the project's name.

    Used when the LLM cannot generate grounded questions (malformed reply,
    no key, call failure) so a project session always starts.
    """
    name = (project_name or "your project").strip() or "your project"
    return [
        f"Explain {name}. What problem does it solve, and who is it for?",
        f"Walk me through how {name} works under the hood, step by step.",
        f"What was the hardest technical problem you hit while building {name}, and how did you solve it?",
        f"How did you evaluate {name} \u2014 what numbers or tests prove it works well?",
        f"If {name} suddenly had ten thousand users, what would break first, and how would you fix it?",
    ]