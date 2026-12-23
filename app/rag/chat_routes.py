"""Narrow routing for assistant help and document navigation, not policy answers."""
import re
import unicodedata


def navigation_intent(question):
    text = unicodedata.normalize('NFD', question.casefold()).replace('đ', 'd')
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = ' '.join(re.findall(r'[a-z0-9]+', text))
    # Full matches prevent a specific policy question from becoming a catalog request.
    patterns = {
        'capabilities': (
            r'(?:ban|bot) (?:co the |co kha nang )?lam (?:duoc )?nhung gi(?: va khong (?:the )?lam(?: duoc)?(?: nhung)? gi)?',
            r'(?:ban|bot) (?:co the )?lam gi',
            r'what can you do',
            r'(?:ban|bot) (?:co the )?giup (?:minh|toi|nhan vien) (?:lam )?(?:duoc )?(?:nhung )?gi',
            r'(?:ban|bot) (?:co the )?ho tro (?:minh|toi) (?:duoc )?(?:nhung )?gi',
            r'(?:ban|bot) (?:co the )?(?:giup|ho tro) (?:gi|duoc gi)? ?(?:cho )?(?:duoc )?(?:minh|toi|nhan vien)? ?(?:duoc )?(?:gi)?',
            r'how can you help(?: me)?',
        ),
        'document_catalog': (
            r'trong tai lieu co nhung gi',
            r'(?:nhung gi|co nhung gi) (?:co )?trong tai lieu',
            r'(?:tai lieu|he thong) (?:co|gom) nhung gi',
            r'(?:liet ke|danh sach|muc luc|tong quan) (?:cac )?tai lieu(?: noi bo)?',
            r'what (?:documents|topics) (?:are available|do you have)',
        ),
        'policy_catalog': (
            r'(?:cac |nhung )?(?:luat|noi quy|quy dinh|chinh sach) (?:cua )?cong ty(?: co nhung gi| gom nhung gi)?',
            r'(?:liet ke|danh sach|tong quan) (?:cac )?(?:noi quy|quy dinh|chinh sach)(?: cong ty| cua cong ty)?',
            r'(?:list|show) (?:the )?company policies',
        ),
    }
    for intent, variants in patterns.items():
        if any(re.fullmatch(pattern, text) for pattern in variants):
            return intent
    return None
