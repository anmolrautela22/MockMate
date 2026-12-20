"""Expanded question bank: DSA topics, CS fundamentals, ML/AI basics.

These sit alongside the interview-round banks in questions.py. Every
question is phrased for speaking out loud — explain the approach, the
complexity, and the trade-offs — because that is what MockMate practises.
Each question carries a difficulty tag (Easy / Medium / Hard) and each
category names the session mode its "Practise this" button starts.
"""

# (question, difficulty)
def _cat(cid, label, group, description, mode, questions):
    return {
        "id": cid, "label": label, "group": group,
        "description": description, "mode": mode,
        "questions": [{"text": text, "difficulty": diff}
                      for text, diff in questions],
    }


BANK = [
    # ---------------- DSA topics ----------------
    _cat("dsa-arrays", "Arrays & Strings", "DSA",
         "Traversal, prefix sums, in-place tricks, string scanning.", "dsa", [
        ("How would you find the maximum subarray sum in an array? Explain the idea behind Kadane's algorithm and its complexity.", "Medium"),
        ("Given an array, how would you move all zeroes to the end while keeping the order of the other elements? What does in-place buy you here?", "Easy"),
        ("How do prefix sums let you answer many range-sum queries fast? When is the preprocessing worth it?", "Easy"),
        ("How would you check whether two strings are anagrams of each other, and what changes if the alphabet is huge?", "Easy"),
        ("Explain how you would rotate an array by k positions in place. Why does the reversal trick work?", "Medium"),
        ("Given an array of prices, how would you find the best single buy-and-sell profit? How does the answer change with unlimited transactions?", "Medium"),
    ]),
    _cat("dsa-hashing", "Hashing", "DSA",
         "Hash maps and sets: frequency counting, complements, collisions.", "dsa", [
        ("How would you find the first non-repeating character in a string? Why is a hash map the natural tool?", "Easy"),
        ("Explain how you would group anagrams from a list of words. What do you use as the hash-map key, and why?", "Medium"),
        ("How does a hash map handle collisions, and what happens to performance when many keys collide?", "Medium"),
        ("Given an array, how would you find the longest subarray with equal numbers of zeroes and ones? Where does hashing help?", "Hard"),
        ("How would you check whether an array contains duplicates within distance k of each other?", "Medium"),
        ("What is the difference between a hash set and a hash map, and when is each the right choice?", "Easy"),
    ]),
    _cat("dsa-two-pointers", "Two Pointers & Sliding Window", "DSA",
         "Shrinking search spaces and maintaining a moving window.", "dsa", [
        ("How would you check whether a string is a palindrome using two pointers? What about ignoring spaces and punctuation?", "Easy"),
        ("Given a sorted array, how would you find a pair that sums to a target? Why does sorting make two pointers valid?", "Easy"),
        ("Explain the sliding-window idea: how would you find the longest substring without repeating characters?", "Medium"),
        ("How would you find the smallest subarray whose sum is at least a target value? When does the window shrink?", "Medium"),
        ("How would you trap rain water between bars of different heights? Explain the two-pointer logic out loud.", "Hard"),
        ("What is the difference between a fixed-size and a variable-size sliding window, and how do you decide which one a problem needs?", "Medium"),
    ]),
    _cat("dsa-stack-queue", "Stack & Queue", "DSA",
         "LIFO/FIFO thinking, monotonic stacks, BFS frontiers.", "dsa", [
        ("How would you check whether a string of brackets is balanced? Why is a stack the right structure?", "Easy"),
        ("Explain how you would implement a queue using two stacks. What is the amortised cost per operation?", "Medium"),
        ("Given daily temperatures, how would you find how many days until a warmer day for each? What makes the stack monotonic?", "Medium"),
        ("How would you evaluate a postfix (reverse Polish) expression? Walk through an example.", "Medium"),
        ("How would you design a stack that also returns its minimum element in constant time?", "Medium"),
        ("Where is a queue the natural structure in real systems? Give two examples and explain why order matters there.", "Easy"),
    ]),
    _cat("dsa-linked-list", "Linked List", "DSA",
         "Pointer manipulation, fast/slow runners, reversal.", "dsa", [
        ("How would you reverse a singly linked list iteratively? Which pointers do you track, and in what order do you move them?", "Easy"),
        ("How would you find the middle node of a linked list in one pass? Why does the fast/slow trick work?", "Easy"),
        ("How would you merge two sorted linked lists into one sorted list without extra memory?", "Medium"),
        ("How would you remove the nth node from the end of a list in a single pass?", "Medium"),
        ("How would you detect where a cycle begins in a linked list, not just that one exists? Explain the maths briefly.", "Hard"),
        ("When would you choose a linked list over an array, and when is that choice a trap in practice?", "Easy"),
    ]),
    _cat("dsa-trees", "Trees & BST", "DSA",
         "Traversals, recursion on structure, search-tree invariants.", "dsa", [
        ("Explain the difference between inorder, preorder, and postorder traversal. When is each one useful?", "Easy"),
        ("How would you find the height of a binary tree? What is the base case, and what is the complexity?", "Easy"),
        ("What property makes a binary search tree fast to search, and how can it degrade into a linked list?", "Easy"),
        ("How would you check whether a binary tree is a valid BST? Why is comparing only parent and children not enough?", "Medium"),
        ("Explain level-order traversal. Which data structure drives it, and where else does that pattern appear?", "Medium"),
        ("How would you find the lowest common ancestor of two nodes in a binary tree? How does the BST version get simpler?", "Hard"),
    ]),
    _cat("dsa-graphs", "Graphs", "DSA",
         "BFS/DFS, shortest paths, connectivity, topological order.", "dsa", [
        ("Explain BFS versus DFS: how do they explore, what structures drive them, and when do you pick each?", "Easy"),
        ("How would you count the number of islands in a grid of land and water cells? What is the complexity?", "Medium"),
        ("How does Dijkstra's algorithm find shortest paths, and why does it fail with negative edge weights?", "Medium"),
        ("How would you detect a cycle in an undirected graph? How does the directed version differ?", "Medium"),
        ("Explain topological sort: what problem does it solve, and how would you order course prerequisites with it?", "Hard"),
        ("Adjacency list versus adjacency matrix: what are the space and time trade-offs of each representation?", "Easy"),
    ]),
    _cat("dsa-dp", "Dynamic Programming", "DSA",
         "Overlapping subproblems, state definition, tabulation.", "dsa", [
        ("Explain dynamic programming in your own words. What two properties must a problem have for DP to apply?", "Easy"),
        ("How would you compute the nth Fibonacci number with DP? Compare memoisation and tabulation.", "Easy"),
        ("Explain the 0/1 knapsack problem: what is the state, what is the transition, and why is it pseudo-polynomial?", "Hard"),
        ("How would you find the length of the longest increasing subsequence? Can you do better than quadratic time?", "Hard"),
        ("A staircase: you can climb 1 or 2 steps at a time. How many ways to reach the top, and how does DP simplify it?", "Easy"),
        ("How would you find the minimum number of coins to make an amount? Why does greedy fail for some coin systems?", "Medium"),
    ]),
    _cat("dsa-sorting", "Sorting & Searching", "DSA",
         "Comparison sorts, binary search variants, partitioning.", "dsa", [
        ("Explain merge sort: how does divide and conquer give it n log n time, and what does it cost in memory?", "Easy"),
        ("How does quicksort work, and what input makes it quadratic? How do you protect against that?", "Medium"),
        ("Binary search on a rotated sorted array: how do you decide which half to search?", "Hard"),
        ("When would you use counting sort or radix sort instead of a comparison sort? What limits them?", "Medium"),
        ("Explain the difference between stable and unstable sorting. When does stability actually matter?", "Easy"),
        ("How would you search for the first and last occurrence of a value in a sorted array with duplicates?", "Medium"),
    ]),
    _cat("dsa-recursion", "Recursion & Backtracking", "DSA",
         "Base cases, call stacks, exploring and undoing choices.", "dsa", [
        ("What are the parts of a correct recursive solution? What goes wrong when the base case is missing or unreachable?", "Easy"),
        ("How would you generate all subsets of a set using backtracking? Explain the choose-explore-unchoose pattern.", "Medium"),
        ("Explain how you would generate all permutations of a string. How many are there, and what does that imply for complexity?", "Medium"),
        ("How would you solve the N-Queens problem with backtracking? How do you prune invalid placements early?", "Hard"),
        ("What is tail recursion, and does your favourite language optimise it? Why does it matter for stack depth?", "Medium"),
        ("How would you print every path from the root to the leaves of a tree? Where does backtracking show up there?", "Medium"),
    ]),

    # ---------------- CS fundamentals ----------------
    _cat("cs-oop", "OOP", "CS fundamentals",
         "Encapsulation, inheritance, polymorphism, abstraction.", "practice", [
        ("What are the four pillars of OOP? Give one small real-world example for each.", "Easy"),
        ("What is the difference between abstraction and encapsulation? People mix them up — separate them clearly.", "Medium"),
        ("Compile-time versus runtime polymorphism: how does each work, and can you give an example of both?", "Medium"),
        ("When is inheritance the wrong tool and composition the better choice? Give a concrete scenario.", "Medium"),
        ("What is an interface, how does it differ from an abstract class, and when do you reach for each?", "Easy"),
        ("Method overriding versus overloading: what is the difference, and what rules govern each?", "Easy"),
    ]),
    _cat("cs-dbms", "DBMS & SQL", "CS fundamentals",
         "Keys, normalisation, joins, indexes, transactions.", "practice", [
        ("What is the difference between a primary key, a foreign key, and a unique key?", "Easy"),
        ("Explain normalisation: what problem do 1NF, 2NF, and 3NF each remove?", "Medium"),
        ("INNER JOIN versus LEFT JOIN: can you explain the difference with a tiny example of rows that appear and disappear?", "Easy"),
        ("How does a database index speed up queries, and what does it cost on writes?", "Medium"),
        ("What are the ACID properties of a transaction? Give a banking example for each letter.", "Medium"),
        ("What is the difference between WHERE and HAVING in SQL? Why can't WHERE filter on aggregates?", "Easy"),
    ]),
    _cat("cs-os", "Operating Systems", "CS fundamentals",
         "Processes, threads, scheduling, memory, deadlocks.", "practice", [
        ("Process versus thread: what do they share, what is private, and why does that matter for performance?", "Easy"),
        ("What happens during a context switch, and why do too many switches hurt throughput?", "Medium"),
        ("What is virtual memory? How do paging and page faults let a program use more memory than the machine has?", "Medium"),
        ("What are the four conditions for deadlock, and how can a system prevent or avoid it?", "Hard"),
        ("Explain race conditions with a small example. How do mutexes and semaphores differ in fixing them?", "Medium"),
        ("What does an operating system actually do between you pressing a key and a character appearing on screen?", "Easy"),
    ]),
    _cat("cs-networks", "Computer Networks", "CS fundamentals",
         "TCP/UDP, HTTP, DNS, the request lifecycle.", "practice", [
        ("TCP versus UDP: what guarantees does each give, and which applications choose which — and why?", "Easy"),
        ("What happens, step by step, when you type a URL and press Enter?", "Medium"),
        ("What does DNS do, and what is the difference between recursive and iterative resolution?", "Medium"),
        ("HTTP versus HTTPS: what does TLS add, and how does the handshake establish trust?", "Medium"),
        ("Explain the TCP three-way handshake. Why three steps and not two?", "Medium"),
        ("What is the difference between a MAC address and an IP address? Why do we need both?", "Easy"),
    ]),

    # ---------------- ML / AI ----------------
    _cat("ml-concepts", "ML Concepts", "ML / AI",
         "Supervised learning, bias-variance, regularisation.", "practice", [
        ("Supervised versus unsupervised learning: what is the difference, with one example task for each?", "Easy"),
        ("What is overfitting, how do you detect it, and name three ways to fight it?", "Easy"),
        ("Explain the bias-variance trade-off in plain words. Where does model complexity sit in it?", "Medium"),
        ("Precision versus recall: how do you define both, and which matters more for a spam filter versus cancer screening?", "Medium"),
        ("What does regularisation do — compare L1 and L2 penalties and when each is preferred?", "Medium"),
        ("Why do we split data into train, validation, and test sets? What goes wrong if you tune on the test set?", "Easy"),
    ]),
    _cat("ml-deep-learning", "Deep Learning", "ML / AI",
         "Neural nets, training dynamics, architectures.", "practice", [
        ("How does a neural network learn? Walk through forward pass, loss, backpropagation, and gradient descent in that order.", "Medium"),
        ("Why do neural networks need non-linear activation functions? Compare ReLU, sigmoid, and tanh.", "Easy"),
        ("What is a CNN and why is it suited to images? Explain convolution and pooling briefly.", "Medium"),
        ("What problem do RNNs and LSTMs solve, and why have transformers largely replaced them for sequences?", "Hard"),
        ("Explain attention in transformers: what are queries, keys, and values doing?", "Hard"),
        ("What is dropout, and why does randomly switching off neurons during training help generalisation?", "Medium"),
    ]),
    _cat("ml-evaluation", "Model Evaluation", "ML / AI",
         "Metrics, validation design, leakage, honest numbers.", "practice", [
        ("Accuracy can lie: can you give a scenario where 99% accuracy is a useless model, and what would you report instead?", "Easy"),
        ("Explain cross-validation: how does k-fold work and what does it estimate better than a single split?", "Medium"),
        ("What is data leakage? Give two ways it sneaks into a pipeline and inflates your score.", "Medium"),
        ("Explain the ROC curve and AUC in plain language. What does an AUC of 0.5 mean?", "Medium"),
        ("Your model scores 95% in testing but fails on real users — how would you debug that, step by step?", "Hard"),
        ("How would you evaluate a recommender system offline, and why might offline winners lose online?", "Hard"),
    ]),
]

# Difficulty assigned to the interview-round banks (questions.py MODES).
ROUND_DIFFICULTY = {
    "project": "Medium",
    "hr": "Easy",
    "dsa": "Easy",
    "resume": "Medium",
    "faang_dsa": "Hard",
    "startup": "Medium",
    "service_hr": "Easy",
    "jd": "Medium",
}

DIFFICULTIES = ("Easy", "Medium", "Hard")


def bank_categories(modes: dict) -> list[dict]:
    """All categories: expanded bank first, then interview rounds."""
    categories = [dict(c) for c in BANK]
    for mode_id, info in modes.items():
        if info.get("hidden"):
            continue
        categories.append({
            "id": mode_id,
            "label": info["label"],
            "group": "Interview rounds",
            "description": info["description"],
            "mode": mode_id,
            "questions": [
                {"text": text,
                 "difficulty": ROUND_DIFFICULTY.get(mode_id, "Medium")}
                for text in info["questions"]
            ],
        })
    return categories
