from bs4 import BeautifulSoup, Comment
import pandas as pd
import re
from bs4.element import NavigableString
import requests


def parse_html_content(html_content):

    if html_content is None:
        return []
    
    if not isinstance(html_content, (str, bytes)):
        try:
            html_content = str(html_content).replace('<!---->','')
        except Exception as e:
            raise ValueError("Provided html_content is not a valid string or bytes: " + str(e))
    
    try:
        soup = BeautifulSoup(html_content, "html.parser")
    except Exception as e:
        raise ValueError("Error parsing HTML content: " + str(e))
    
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    def extract_content(element):
        content = []
        for idx,child in enumerate(element.children):
            if child is None:
                continue
            elif isinstance(child, Comment):
                continue
            elif hasattr(child, 'name') and child.name:
                if child.name in ['h3','h4']:
                    section_title = child.get_text(strip=True)
                    if section_title:
                        content.append(dict({"header": section_title, "content": []}))
                elif child.name in ['h6']:
                    text=child.get_text(strip=True)
                    text = re.sub(r'\s+', ' ', text).strip()
                    if text:
                        if content and isinstance(content[-1], dict) and "content" in content[-1]:
                            content[-1]["content"].append(text)
                        else:
                            content.append(text)
                elif child.name in ['p', 'span','b']:
                    text = child.get_text(separator=" ", strip=False)
                    text = re.sub(r'\s+', ' ', text).strip()
                    if text:
                        if content and isinstance(content[-1], dict) and "content" in content[-1]:
                            content[-1]["content"].append(text)
                        else:
                            content.append(text)
                elif child.name == 'ul':
                    list_items = child.find_all('li')
                    list_content = "\n".join([li.get_text(strip=True) for li in list_items])
                    list_content = re.sub(r'\s+', ' ', list_content).strip()
                    if list_content:
                        if content and isinstance(content[-1], dict) and "content" in content[-1]:
                            content[-1]["content"].append(list_content)
                        else:
                            content.append(list_content)
                elif child.name == 'tr':
                    row_content = []
                    for td in child.find_all('td'):
                        row_content.append(td.get_text(strip=True))
                    if row_content:
                        content.append(" ".join(row_content))
                else:
                    sub_content = extract_content(child)
                    if sub_content:
                        content.extend(sub_content)
            elif isinstance(child, NavigableString):
                text = child.strip()
                text = re.sub(r'\s+', ' ', text).strip()
                if text:
                    if content and isinstance(content[-1], dict) and "content" in content[-1]:
                        content[-1]["content"].append(text)
                    else:
                        content.append(text)
            else:
                continue
        return content
 

    extracted_content = extract_content(soup)
    return extracted_content


def make_human_readable(parsed_content):
    def traverse_content(content):
        result = []
        for item in content:
            if isinstance(item, dict):
                header = item.get("header", "")
                if header:
                    result.append(f"\n{header.upper()}\n{'-' * len(header)}")
                sub_content = traverse_content(item.get("content", []))
                result.append(sub_content)
            elif isinstance(item, str):
                result.append(item)
        return "\n".join(result)

    return traverse_content(parsed_content)