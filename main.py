import requests
import json
import re
import time

# Use a session object to maintain cookies and headers across requests
session = requests.Session()
# Set a user-agent to mimic a real browser, which is often required
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
})

def get_initial_data(username):
    """
    Fetches the initial user profile page and extracts the embedded JSON data.
    This gives us the user's profile info and the first batch of posts.
    """
    profile_url = f"https://9gag.com/u/{username}"
    print(f"[*] Fetching initial page: {profile_url}")
    
    try:
        response = session.get(profile_url, timeout=10)
        response.raise_for_status()  # Raise an exception for bad status codes (4xx or 5xx)
    except requests.exceptions.RequestException as e:
        print(f"[!] Error fetching initial page: {e}")
        return None, None, None

    # Use regex to find the 'window._config' JSON blob in the HTML
    match = re.search(r'window\._config = JSON\.parse\("(.+?)"\);', response.text)
    
    if not match:
        print("[!] Could not find the config JSON on the page. The site structure may have changed.")
        return None, None, None

    # The extracted string is a JSON string, which itself needs to be parsed.
    # It contains escaped characters, which json.loads can handle.
    json_string = match.group(1).replace('\\"', '"').replace('\\\\', '\\')
    
    try:
        full_data = json.loads(json_string)
        user_profile = full_data.get('data', {}).get('profile', {})
        posts = full_data.get('data', {}).get('posts', [])
        next_cursor = full_data.get('data', {}).get('nextCursor', '')
        return user_profile, posts, next_cursor
    except json.JSONDecodeError:
        print("[!] Failed to parse the extracted JSON data.")
        return None, None, None

def get_paginated_posts(username, cursor):
    """
    Fetches subsequent pages of posts using the API endpoint and the cursor.
    """
    api_url = f"https://9gag.com/u/{username}/posts?{cursor}"
    print(f"[*] Fetching next page of posts: {api_url}")

    try:
        response = session.get(api_url, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        posts = data.get('data', {}).get('posts', [])
        next_cursor = data.get('data', {}).get('nextCursor', '')
        return posts, next_cursor
    except (requests.exceptions.RequestException, json.JSONDecodeError) as e:
        print(f"[!] Error fetching paginated posts: {e}")
        return [], ''

def get_user_comments_for_post(post_id, target_user_id):
    """
    Fetches comments for a single post and filters for those by the target user.
    NOTE: This is rate-limit sensitive. Use with caution.
    """
    print(f"[*] Fetching comments for post ID: {post_id}...")
    
    # This is a simplified API URL for comments. The 'appId' may change.
    # We set a large count to try and get all comments in one go.
    comments_api_url = f"https://comment.9gag.com/v2/comments.json?appId=a_dd8f2b7d304a10edaf6f29517ea0ca4100a43d1b&url=http://9gag.com/gag/{post_id}&count=100&order=score"
    
    user_comments = []
    
    try:
        response = session.get(comments_api_url, timeout=10)
        response.raise_for_status()
        data = response.json()

        comments_list = data.get('payload', {}).get('comments', [])
        for comment in comments_list:
            if comment.get('user', {}).get('userId') == target_user_id:
                user_comments.append({
                    'text': comment.get('text'),
                    'timestamp': comment.get('timestamp'),
                    'likeCount': comment.get('likeCount')
                })
    except requests.exceptions.RequestException as e:
        print(f"[!] Could not fetch comments for post {post_id}: {e}")

    return user_comments


def scrape_9gag_user(username):
    """Main function to orchestrate the scraping process."""
    
    profile_data, initial_posts, next_cursor = get_initial_data(username)
    
    if not profile_data:
        print(f"[!] Failed to get any data for user '{username}'. Exiting.")
        return

    all_posts = initial_posts
    
    # Loop to get all paginated posts
    while next_cursor:
        # Be a good web citizen and wait a bit between requests
        time.sleep(1)
        
        paginated_posts, next_cursor = get_paginated_posts(username, next_cursor)
        if paginated_posts:
            all_posts.extend(paginated_posts)
        else:
            # Break if there's an error or no more posts
            break

    print(f"\n[+] Found a total of {len(all_posts)} posts for user '{username}'.")
    
    # --- Comment Scraping ---
    # This part is disabled by default because it's very slow and intensive.
    # To enable, set fetch_comments to True.
    fetch_comments = False 
    all_user_comments = {}

    if fetch_comments:
        print("\n[*] Starting to fetch user comments from each post. This may take a long time...")
        target_user_id = profile_data.get('userId')
        for i, post in enumerate(all_posts):
            post_id = post.get('id')
            print(f"--- Processing post {i+1}/{len(all_posts)} ({post_id}) ---")
            
            # Add a delay to avoid getting blocked
            time.sleep(1.5) 
            
            comments = get_user_comments_for_post(post_id, target_user_id)
            if comments:
                all_user_comments[post_id] = comments

    # --- Prepare Final Output ---
    final_data = {
        "profile": profile_data,
        "posts": all_posts,
    }
    
    if fetch_comments:
        final_data["user_comments_on_posts"] = all_user_comments


    # Save the results to a file
    output_filename = f"9gag_data_{username}.json"
    with open(output_filename, 'w', encoding='utf-8') as f:
        json.dump(final_data, f, ensure_ascii=False, indent=4)
        
    print(f"\n[SUCCESS] All data has been saved to {output_filename}")


if __name__ == "__main__":
    target_username = "byzantine_"
    scrape_9gag_user(target_username)
