def levenshtein_distance(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    
    if len(s2) == 0:
        return len(s1)
    
    previous_row = list(range(len(s2) + 1))
    
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    
    return previous_row[-1]


def normalize_skin_name_for_matching(text: str) -> str:
    import re
    normalized = re.sub(r'\([^)]*\)', '', text)
    return normalized.strip()


def levenshtein_score(detected_text: str, skin_text: str) -> float:
    if not detected_text or not skin_text:
        return 0.0
    
    distance = levenshtein_distance(detected_text, skin_text)
    
    max_len = max(len(detected_text), len(skin_text))
    if max_len == 0:
        return 1.0
    
    score = 1.0 - (distance / max_len)
    return max(0.0, score)
