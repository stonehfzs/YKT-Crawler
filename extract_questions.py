import email
from bs4 import BeautifulSoup
import os
import json
import re

# Configuration
MHTML_FILE = r'd:\User\Desktop\考试系统.mhtml'
DB_FILE = r'd:\User\Desktop\questions_db.json'
MD_FILE = r'd:\User\Desktop\extracted_questions.md'

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading DB: {e}")
    return {}

def save_db(db):
    try:
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(db, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving DB: {e}")

def extract_from_mhtml(file_path):
    print(f"Reading file: {file_path}")
    if not os.path.exists(file_path):
        print("File does not exist!")
        return []

    try:
        with open(file_path, 'rb') as f:
            msg = email.message_from_binary_file(f)
    except Exception as e:
        print(f"Error parsing file: {e}")
        return []

    html_content = None
    for part in msg.walk():
        if part.get_content_type() == 'text/html':
            html_content = part.get_payload(decode=True)
            break
    
    if not html_content:
        print("No HTML content found.")
        return []

    soup = BeautifulSoup(html_content, 'html.parser')
    
    questions = []
    result_items = soup.find_all('div', class_='result_item')
    
    for item in result_items:
        q_data = {}
        
        # Type
        type_div = item.find('div', class_='item-type')
        raw_type = type_div.get_text(strip=True) if type_div else "Unknown"
        
        # Clean type name (e.g., "1.单选题(1分)" -> "单选题")
        match = re.search(r'[\d\.]*([^\(\)]+)', raw_type)
        q_data['category'] = match.group(1) if match else raw_type
        
        # Body
        body_div = item.find('div', class_='item-body')
        if body_div:
            # Question Text
            h4 = body_div.find('h4')
            if h4:
                q_data['question'] = h4.get_text(strip=True)
            
            # Options
            options = []
            ul = body_div.find('ul')
            if ul:
                lis = ul.find_all('li')
                for li in lis:
                    # Try finding radio inputs (Single Choice)
                    opt_label_span = li.find('span', class_='radioInput')
                    opt_text_span = li.find('span', class_='radioText')
                    
                    # If not found, try finding checkbox inputs (Multiple Choice)
                    if not opt_label_span:
                        opt_label_span = li.find('span', class_='checkboxInput')
                    if not opt_text_span:
                        opt_text_span = li.find('span', class_='checkboxText')
                    
                    label = ""
                    if opt_label_span:
                        label = opt_label_span.get_text(strip=True)
                        if len(label) > 1 and label[0].isalpha():
                             label = label[0]

                    text = opt_text_span.get_text(strip=True) if opt_text_span else ""
                    options.append(f"{label}. {text}")
            q_data['options'] = options

        # Correct Answer
        answer_text = ""
        # Find text "正确答案："
        # The structure seems to be text nodes or spans.
        # Let's look for the text in the whole item text content
        # But we need to be precise.
        # In the inspection, "正确答案：" was a separate string.
        
        # Strategy: Iterate over all strings, find "正确答案：", take the next one.
        all_strings = list(item.stripped_strings)
        try:
            # Find index of string containing "正确答案"
            # It might be "正确答案：" or "正确答案：\n"
            idx = -1
            for i, s in enumerate(all_strings):
                if "正确答案" in s:
                    idx = i
                    break
            
            if idx != -1 and idx + 1 < len(all_strings):
                answer_text = all_strings[idx+1]
        except ValueError:
            pass
        
        q_data['answer'] = answer_text
        questions.append(q_data)
        
    return questions

def deduplicate_db(db):
    removed_count = 0
    for category in db:
        unique_questions = []
        seen_questions = set()
        
        for q in db[category]:
            # Use question text as unique key, normalize whitespace
            q_text = q.get('question', '').strip()
            
            if q_text and q_text in seen_questions:
                removed_count += 1
                continue
            
            if q_text: # Only add to seen if not empty, though empty questions are weird
                seen_questions.add(q_text)
            unique_questions.append(q)
        
        db[category] = unique_questions
    return removed_count

def update_db(db, new_questions):
    count = 0
    for q in new_questions:
        cat = q.get('category', 'Unknown')
        if cat not in db:
            db[cat] = []
        
        # Check for duplicates (by question text)
        new_q_text = q.get('question', '').strip()
        exists = False
        for existing_q in db[cat]:
            if existing_q.get('question', '').strip() == new_q_text:
                exists = True
                break
        
        if not exists:
            db[cat].append(q)
            count += 1
    return count

def generate_markdown(db, output_path):
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"# 题库汇总\n\n")
        
        # Sort categories: Single Choice first, then Multiple, then others
        def sort_key(k):
            if '单选' in k: return 0
            if '多选' in k: return 1
            return 2
            
        sorted_categories = sorted(db.keys(), key=sort_key)
        
        for category in sorted_categories:
            f.write(f"## {category}\n\n")
            
            for i, q in enumerate(db[category], 1):
                f.write(f"### {i}. {q.get('question', '')}\n\n")
                
                for opt in q.get('options', []):
                    f.write(f"- {opt}\n")
                
                f.write(f"\n**正确答案：** {q.get('answer', '')}\n")
                f.write("\n---\n\n")

def main():
    # 1. Load existing DB
    db = load_db()
    
    # 2. Extract new questions
    new_questions = extract_from_mhtml(MHTML_FILE)
    print(f"Extracted {len(new_questions)} questions from file.")
    
    # 3. Update DB
    added_count = update_db(db, new_questions)
    print(f"Added {added_count} new questions to database.")

    # 4. Deduplicate DB (ensure no duplicates exist)
    removed_count = deduplicate_db(db)
    if removed_count > 0:
        print(f"Removed {removed_count} duplicate questions from database.")
    
    # 5. Save DB
    save_db(db)
    
    # 6. Generate Markdown
    generate_markdown(db, MD_FILE)
    print(f"Markdown file updated: {MD_FILE}")

if __name__ == "__main__":
    main()
