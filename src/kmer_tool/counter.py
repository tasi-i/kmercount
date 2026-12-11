""" 
Count overlapping, case-sensitive k-mers in uppercase DNA text.

    Return only observed k-mers with positive integer counts. Return an empty
    dictionary if k exceeds len(text). The CLI guarantees k >= 1 and A/C/G/T input.
    Reverse complements are counted separately.//can try two bit system.
    """
def count_kmers(text: str, k: int, counts: dict) -> dict[str, int]:
    #if k<= 0 or k > len(text):
    #   return {}
    for i in range(len(text) - k + 1):  # empty if k > len(text) or text == ""
        kmer = text[i:i + k]
        counts[kmer] = counts.get(kmer, 0) + 1
    return counts