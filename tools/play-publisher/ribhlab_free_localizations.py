#!/usr/bin/env python3
"""Add missing FREE French/Arabic Google Play store listing localizations.

RivoTalk and RivoMeasure already published in Production. This only creates
missing language metadata; NO app binary, default listing, store graphics, icon,
pricing, geographical distribution, track, or purchases are changed.
"""
import argparse,json
from googleapiclient.discovery import build
from publish import get_credentials
COPY={
 "com.ribhlab.rivotalk":{
  "code":14,
  "fr-FR":{
   "title":"RivoTalk : Talkie-walkie",
   "shortDescription":"Parlez hors ligne via Bluetooth : talkie-walkie, groupe et chat local.",
   "fullDescription":"""Transformez deux téléphones Android proches en talkies-walkies avec RivoTalk. Parlez sans connexion Internet grâce au Bluetooth et communiquez avec les membres de votre groupe.

COMMUNICATION LOCALE
• Créez un groupe sur un téléphone et rejoignez-le depuis un appareil Bluetooth associé.
• Maintenez le bouton PTT pour parler, puis relâchez-le pour écouter.
• Échangez des messages dans le groupe et gérez les membres de la session.
• Choisissez la sortie audio : haut-parleur, écouteur ou périphérique Bluetooth connecté.
• Sur les téléphones compatibles, le Wi-Fi Direct peut servir de relais facultatif après vérification du pair, si le Bluetooth devient faible.

AIDE ET SÉCURITÉ
• Guide de démarrage intégré en français, anglais et arabe.
• Codes de vérification des appareils et connexions locales chiffrées.
• Aucune création de compte, carte SIM ou connexion Internet n'est requise pour les échanges locaux.

Le téléphone hôte relaie les communications et peut accéder à l'audio. La portée et le relais Wi-Fi Direct dépendent des appareils et de l'environnement. Des publicités Google AdMob peuvent utiliser Internet et collecter certaines données suivant vos choix de confidentialité."""
  },
  "ar":{
   "title":"RivoTalk: جهاز لاسلكي",
   "shortDescription":"تحدث دون إنترنت عبر البلوتوث. ووكي توكي ورسائل جماعية محلية.",
   "fullDescription":"""حوّل هواتف أندرويد القريبة إلى أجهزة اتصال لاسلكي مع RivoTalk. تحدث مع الآخرين عبر البلوتوث بدون الحاجة إلى اتصال بالإنترنت.

التواصل المحلي
• أنشئ مجموعة على الهاتف الأول، ثم انضم إليها من هاتف مقترن عبر البلوتوث.
• اضغط مطولاً على زر PTT للتحدث، ثم اترك الزر للاستماع.
• تبادل الرسائل النصية داخل المجموعة وتحكم في أعضاء الجلسة.
• اختر مخرج الصوت: مكبر الهاتف، سماعة الأذن أو سماعة بلوتوث متصلة.
• على الهواتف المتوافقة، قد يستخدم التطبيق Wi-Fi Direct كاتصال احتياطي بعد التحقق من الجهاز الآخر عند ضعف البلوتوث.

المساعدة والخصوصية
• دليل استعمال داخل التطبيق بالعربية والفرنسية والإنجليزية.
• رموز للتحقق من الأجهزة واتصالات محلية مشفّرة.
• التواصل المحلي لا يحتاج إلى حساب أو شريحة اتصال أو إنترنت.

الهاتف المضيف يعيد توجيه الاتصالات ويمكنه الوصول إلى الصوت. يعتمد مدى الاتصال والانتقال إلى Wi-Fi Direct على الجهاز والظروف المحيطة. قد تستعمل إعلانات Google AdMob الاتصال بالإنترنت وتعالج بعض البيانات وفق خيارات الخصوصية."""
  }
 },
 "com.ribhlab.ribhmeasure":{
  "code":14,
  "fr-FR":{
   "title":"RivoMeasure : Mesures & Plans",
   "shortDescription":"Mesurez pièces, surfaces et volumes. Plans 2D/3D, règle et GPS.",
   "fullDescription":"""RivoMeasure réunit plusieurs outils pratiques de mesure et de planification sur votre téléphone Android.

MESURER UNE PIÈCE ET CRÉER UN PLAN
• Saisissez vos dimensions pour calculer la surface au sol, le périmètre, la surface des murs et le volume.
• Visualisez un plan 2D ou un modèle 3D.
• Enregistrez vos projets, partagez vos résultats et exportez des plans en PDF.

AUTRES OUTILS DE MESURE
• Règle à l'écran avec étalonnage.
• Mesure par caméra à partir d'un objet de référence.
• Niveau à bulle et outils GPS de distance et de surface.
• Historique des mesures enregistré localement.
• Unités métriques ou impériales.

MESURE AVEC AR
Sur les appareils compatibles, utilisez ARCore pour explorer la mesure assistée par caméra. La planification manuelle reste disponible si votre téléphone ne prend pas en charge ARCore.

Les mesures fournies sont des estimations dont la précision dépend de l'appareil et des conditions d'utilisation. Vérifiez toujours les résultats avant tout chantier, relevé professionnel ou usage lié à la sécurité."""
  },
  "ar":{
   "title":"RivoMeasure: قياس ومخططات",
   "shortDescription":"قِس الغرف والمساحات والأحجام، وأنشئ مخططات 2D/3D بأدوات GPS.",
   "fullDescription":"""يجمع RivoMeasure أدوات قياس وتخطيط عملية على هاتف أندرويد.

قياس الغرف وإنشاء المخططات
• أدخل أبعاد الغرفة لحساب مساحة الأرضية والمحيط ومساحة الجدران والحجم.
• اعرض مخططاً ثنائي الأبعاد أو نموذجاً ثلاثي الأبعاد.
• احفظ مشاريع الغرف وشارك النتائج وصدر المخططات بصيغة PDF.

أدوات قياس إضافية
• مسطرة على الشاشة قابلة للمعايرة.
• قياس بالكاميرا باستعمال عنصر مرجعي معروف.
• ميزان استواء وأدوات GPS لقياس المسافات والمساحات.
• سجل محلي للقياسات مع وحدات مترية أو إمبريالية.

القياس بالواقع المعزز
في الأجهزة المتوافقة، يمكنك استعمال ARCore لاستكشاف القياس بمساعدة الكاميرا. يبقى التخطيط اليدوي متاحاً للأجهزة الأخرى.

القياسات تقديرية وقد تختلف دقتها بحسب الهاتف والظروف المحيطة. تحقق من النتائج قبل أعمال البناء أو المسح المهني أو أي استعمال يتعلق بالسلامة."""
  }
 }
}

def publish(package):
  spec=COPY[package]; code=spec["code"]
  api=build("androidpublisher","v3",credentials=get_credentials(),cache_discovery=False).edits()
  edit=api.insert(packageName=package,body={}).execute()["id"]
  kw=dict(packageName=package,editId=edit)
  committed=False
  try:
    production=api.tracks().get(**kw,track="production").execute().get("releases",[])
    if not any(r.get("status")=="completed" and str(code) in [str(v) for v in r.get("versionCodes",[])] for r in production):
      raise RuntimeError("Expected published Production version absent; refusing store edit")
    before=api.listings().list(**kw).execute().get("listings",[])
    locales={x["language"] for x in before}
    if "en-US" not in locales:raise RuntimeError("Default English Play listing missing")
    pending=[]
    for locale in ("fr-FR","ar"):
      if locale in locales:
        print("RIBHLAB_LOCALIZATION_ALREADY_EXISTS="+json.dumps({"package":package,"language":locale}),flush=True)
        continue
      value=spec[locale]
      assert 1<=len(value["title"])<=30
      assert 1<=len(value["shortDescription"])<=80
      assert 100<=len(value["fullDescription"])<=4000
      api.listings().update(**kw,language=locale,body=value).execute()
      pending.append(locale)
    if not pending:
      print("RIBHLAB_LOCALIZATION_NOOP="+package,flush=True);return
    after=api.listings().list(**kw).execute().get("listings",[])
    bylang={x["language"]:x for x in after}
    for locale in pending:
      if bylang.get(locale,{}).get("shortDescription")!=spec[locale]["shortDescription"]:
        raise RuntimeError("Saved new translation not identical")
    old_en=next(x for x in before if x["language"]=="en-US")
    new_en=bylang["en-US"]
    if any(old_en.get(k)!=new_en.get(k) for k in ("title","shortDescription","fullDescription")):
      raise RuntimeError("Existing English listing was modified unexpectedly")
    api.validate(**kw).execute()
    result=api.commit(**kw,changesNotSentForReview=False,
                      changesInReviewBehavior="ERROR_IF_IN_REVIEW").execute()
    committed=True
    print("RIBHLAB_FREE_LANGUAGES_SUBMITTED="+json.dumps({
      "package":package,"languages":pending,"code":code,
      "defaultEnglishUnchanged":True,"productionUnchanged":True,
      "noGraphicsOrAABTouched":True,"notSentForReview":False,
      "editId":result.get("id")},ensure_ascii=False),flush=True)
  finally:
    if not committed:
      try:api.delete(**kw).execute()
      except Exception:print("RIBHLAB_FREE_LOCALE_EDIT_CLEANUP_WARNING="+package,flush=True)

if __name__=="__main__":
 p=argparse.ArgumentParser()
 p.add_argument("--package",choices=list(COPY),required=True)
 p.add_argument("--apply",action="store_true")
 args=p.parse_args()
 if args.apply:publish(args.package)
 else:
  print(json.dumps({k:{locale:{f:len(info[f]) for f in ("title","shortDescription","fullDescription")}
                              for locale,info in v.items() if locale in ("fr-FR","ar")}
                    for k,v in COPY.items()},ensure_ascii=False,indent=2))
