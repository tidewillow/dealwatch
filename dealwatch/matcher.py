"""Unicode-aware substring matching for normalized posts."""


def match_keywords(post, keywords):
    text = f"{post.get('title', '')} {post.get('snippet') or ''}".casefold()
    return [keyword for keyword in keywords if keyword and keyword.casefold() in text]
