"""Read-only catalogue requests shared by text and voice."""
import re
import unicodedata
from . import domain as d

LEX = """
spicy ಸ್ಪೈಸಿ स्पाइसी
within ಒಳಗೆ
omit ಇಲ್ಲದೇ
without bina
currency ರೂಪಾಯಿಯಲ್ಲಿ ರೂಪಾಯಿಗೆ
minutes ನಿಮಿಷದ मिनटों
veg ವೆಜ वेजिटेरियन
kung कुंग ಕುಂಗ್
quinoa क्विनोआ ಕ್ವಿನೋವಾ
medu मेदु ಮೆದು
chettinad चेट्टिनाड ಚೆಟ್ಟಿನಾಡ್
pao पाओ ಪಾವೊ
rava रवा ರವೆ
chikki चिक्की ಚಿಕ್ಕಿ
grilled ग्रिल्ड ಗ್ರಿಲ್ಡ್
curry करी ಕರಿ
chaat चाट ಚಾಟ್
bhel भेल ಭೇಲ್
chocolate चॉकलेट ಚಾಕೊಲೇಟ್
rogan रोगन ರೋಗನ್
schezwan शेज़वान ಶೆಜ್ವಾನ್
millet मिलेट ಮಿಲೆಟ್
prawn झींगा ಸೀಗಡಿ
kathi काठी ಕಾಠಿ
custard कस्टर्ड ಕಸ್ಟರ್ಡ್
brownie ब्राउनी ಬ್ರೌನಿ
fry फ्राई ಫ್ರೈ
roll रोल ರೋಲ್
dabeli दाबेली ದಾಬೇಲಿ
peanut मूंगफली ಕಡಲೆಕಾಯಿ
bowl बाउल ಬೌಲ್
paratha पराठा ಪರಾಠ
crab केकड़ा ಏಡಿ
sprouts स्प्राउट्स ಮೊಳಕೆ
aloo आलू ಆಲೂ
khichdi खिचड़ी ಖಿಚಡಿ
fruit फ्रूट ಫ್ರೂಟ್
chilli चिली ಚಿಲ್ಲಿ
hyderabadi हैदराबादी ಹೈದರಾಬಾದಿ
josh जोश ಜೋಶ್
biryani बिरयानी बिरियानी बिर्यानी ಬಿರಿಯಾನಿ ಬಿರ್ಯಾನಿ ಬಿರಿಯಾಣಿ biriyani beriyani
dosa डोसा दोसा ದೋಸೆ ದೋಸಾ dose
idli इडली ಇಡ್ಲಿ
sambar सांभर ಸಾಂಬಾರ್
paneer पनीर ಪನೀರ್ ಪನಿರ್
masala मसाला ಮಸಾಲೆ ಮಸಾಲಾ
mysore मैसूर ಮೈಸೂರು
rice चावल ಅನ್ನ ಅಕ್ಕಿ ರೈಸ್ chawal
chicken चिकन ಚಿಕನ್ ಕೋಳಿ
egg अंडा अंडे ಮೊಟ್ಟೆ
mutton मटन ಮಟನ್
veg शाकाहारी वेज ಸಸ್ಯಾಹಾರಿ ವೆಜ್ vegetarian
dum दम ದಮ್
dal दाल ದಾಲ್
makhani मखनी ಮಖನಿ
butter बटर ಬಟರ್
tikka टिक्का ಟಿಕ್ಕಾ
kadai कड़ाही कढ़ाई ಕಡಾಯಿ
salad सलाद ಸಲಾಡ್
jeera जीरा ಜೀರಾ
lemon नींबू ನಿಂಬೆ
fried फ्राइड ಫ್ರೈಡ್
noodles नूडल्स ನೂಡಲ್ಸ್
hakka हक्का ಹಾಕ್ಕಾ
manchurian मंचूरियन ಮಂಚೂರಿಯನ್
thali थाली ಥಾಲಿ
puri पूरी पुरी ಪುರಿ ಪೂರಿ
pani पानी ಪಾನಿ
chole छोले ಚೋಲೆ
bhature भटूरे ಭಟೂರೆ
pav पाव ಪಾವ್
bhaji भाजी ಭಾಜಿ
vada वड़ा ವಡೆ
upma उपमा ಉಪ್ಮಾ
gulab गुलाब ಗುಲಾಬ್
jamun जामुन ಜಾಮೂನ್ ಜಾಮೂನು
rasmalai रसमलाई ರಸಮಲೈ
fish मछली ಮೀನು
spicy तीखा तीखी तीखे मसालेदार ಖಾರ ಖಾರವಾದ ಖಾರವಾಗಿ teekha tikha
or या और ಮತ್ತು ಅಥವಾ and
without बिना छोड़कर ಬಿಟ್ಟು avoid except skip no
omit नहीं ಬೇಡ ಇಲ್ಲದೆ ಇಲ್ಲದ ರಹಿತ nahi beda illade
cheap सस्ता सस्ती सस्ते ಅಗ್ಗದ ಕಡಿಮೆಬೆಲೆಯ cheaper sasta
fast जल्दी ಬೇಗ faster
more ಇನ್ನಷ್ಟು औरभी
minutes मिनट ನಿಮಿಷ ನಿಮಿಷಗಳಲ್ಲಿ min mins
currency रुपये रुपए ರೂಪಾಯಿ ರೂಪಾಯಿಗಿಂತ ರೂಪಾಯಿಗಳ ರೂಪಾಯಿಯ rupees rs
within अंदर तक ಒಳಗೆ ಒಳಗಿನ ಒಳಗಾಗಿ andar upto
under नीचे कम ಕಡಿಮೆ below
"""

MAP={unicodedata.normalize("NFKC",v):k for line in LEX.strip().splitlines()
     for k,*variants in [line.split()] for v in variants}

FILL=set("""show find suggest recommend me please some something omething the a i want am craving feel like can you options food dishes but mujhe dikhao chahiye kuch ke mein doondho मुझे दिखाओ दिखाइए दिखाना चाहिए कोई कुछ खाना वाला वाली के में से की का दाम कृपया बताओ मुझे ನನಗೆ ತೋರಿಸಿ ತೋರಿಸು ಬೇಕು ಬೇಕಾಗಿದೆ ಕೊಡಿ ಏನಾದರೂ ಆಹಾರ ಇರುವ ದ ರ ಒಳಗಡೆ ರೂಪಾಯಿಗೆ nanage beku torisi""".split())

FILL.update("hey genie kindly could would get looking for give craving really right now available दिखा बताइए दिखाना ढूंढो ढूँढो चाहिए मुझे दिखाओ दिखाना ದಯವಿಟ್ಟು ತೋರಿಸು ನನಗೆ ತಿನ್ನಲು ತಿನ್ನಬೇಕು ಬೇಕಿದೆ ತಿಳಿಸಿ दिखाइये ಸ್ವಲ್ಪ".split())

PHRASES={
    "i’d like":"i want","i'd like":"i want","i’m":"i am","i'm":"i am",
    "less than":"under","no more than":"within","at most":"within",
    "के अंदर":"within","से कम":"under","से नीचे":"under",
    "ಕೆಳಗೆ":"under","ರೂಪಾಯಿಯೊಳಗೆ":"within","ನಿಮಿಷದೊಳಗೆ":"minutes within",
    "ಅಕ್ಕಿಯಿಲ್ಲದೆ":"rice omit","ಅನ್ನವಿಲ್ಲದೆ":"rice omit","ಪನೀರ್ ಇಲ್ಲದೆ":"paneer omit",
    "ಚಿಕನ್ ಇಲ್ಲದೆ":"chicken omit","तीन सौ":"300","दो सौ":"200","पाँच सौ":"500",
    "ಮೂರು ನೂರು":"300","ಇನ್ನೂರು":"200","ಐನೂರು":"500",
    "two hundred":"200","three hundred":"300","five hundred":"500",
    "thirty":"30","twenty":"20","तीस":"30","बीस":"20","ಇಪ್ಪತ್ತು":"20","ಮೂವತ್ತು":"30",
    "ke andar":"within","se kam":"under","ಕೆ ಒಳಗೆ":"within",
    "ನನಗೆ ಬೇಕಾಗಿರುವುದು":"","in the mood for":"","that arrives in":"within",
    "that can arrive in":"within","delivered in":"within","and within":"within",
}

def parse(raw):
    lang=2 if re.search('[ಅ-೿]',raw) else 1 if re.search('[ऀ-ॿ]',raw) else 0
    text=d.catalogue_term(raw)
    text=''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    text=re.sub(r'(?<=\d)(?=[^\d\s])',' ',text)
    text=re.sub(r"(\d+)\s*(?:रुपये|रुपए|रुपया|ರೂಪಾಯಿಗಿಂತ)\s*(?:से कम|से नीचे|ಕಡಿಮೆ)",r"under \1 ",text)

    for src,dst in sorted(PHRASES.items(),key=lambda kv:-len(kv[0])):
        text=re.sub(r'(?<!\S)'+re.escape(src)+r'(?=\s|$|[.,?!।])',dst,text)

    text=re.sub(r'([0-9]+)',r' \1 ',text.replace("i'm","i am").replace('up to','within'))
    tokens=[MAP.get(t,t) for t in re.split(r'[\s,।?!₹.]+',text) if t]
    parts=[t for t in tokens if t not in FILL and t!='currency']

    if len(parts)==1 and parts[0] in ('cheap','fast','more'):
        return lang,parts[0]

    args={}
    for k in ('minutes','price'):
        for i,v in enumerate(parts):
            if not v.isdecimal():
                continue
            unit=parts[i+1:i+2]==['minutes']
            if unit!=(k=='minutes'):
                continue
            a,b=i,i+1+unit
            if a and parts[a-1] in ('within','under'):
                a-=1
            if a==i and b<len(parts) and parts[b] in ('within','under') and not (b+1<len(parts) and parts[b+1].isdecimal()):
                b+=1
            if a==i and b==i+1:
                continue
            if len(v)>5 or int(v)<1:
                return lang,None
            cap=int(v)-int('under' in parts[a:b])
            if cap<1:
                return lang,None
            args['max_eta' if unit else 'max_price']=cap
            del parts[a:b]
            break

    omit=set()
    if 'without' in parts and parts[-1]=='without':
        parts[-1]='omit'

    if 'without' in parts or 'omit' in parts:
        if parts.count('without')+parts.count('omit')!=1:
            return lang,None
        if 'without' in parts:
            i=parts.index('without')
            excluded,parts=parts[i+1:],parts[:i]
        else:
            j=parts.index('omit')
            i=j-1
            while i>=2 and parts[i-1]=='or':
                i-=2
            if i<0:
                return lang,None
            excluded,parts=parts[i:j],parts[:i]+parts[j+1:]

        if not excluded or excluded[1::2]!=['or']*(len(excluded)//2) or len(excluded)%2==0:
            return lang,None

        omit=set(excluded[::2])
        if not omit<=set('rice paneer chicken egg meat seafood potato cheese fish mushroom mutton dosa biryani'.split()):
            return lang,None

    for t,k,v in [('spicy','spice','hot'),('veg','diet','veg')]:
        if t in parts:
            args[k]=v
            parts.remove(t)

    term=' '.join(parts)
    if term:
        if not d.is_dish_term(term) or term in ('special','regular','large','combo','dum'):
            return lang,None
        args['query']=term

    if not args and not omit:
        return lang,None

    return lang,(args,omit)
