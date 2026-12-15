/** Arabic texts (phase 1). Key = the English text on screen. Please have an Arabic reader check these before going live. */
export const AR: Record<string, string> = {
  // language switch
  'English': 'English', 'Arabic': 'عربي', 'Language': 'اللغة',
  // My work
  'My work today': 'عملي اليوم', 'All clear. Nothing waits for you.': 'لا يوجد شيء بانتظارك.',
  'Purchase requests to approve': 'طلبات شراء بانتظار موافقتك', 'Overdue tasks': 'مهام متأخرة', 'Tasks due today': 'مهام مستحقة اليوم',
  'Tasks to check (in review)': 'مهام للمراجعة', 'Interviews waiting for you': 'مقابلات بانتظارك', 'Vacancy requests to check': 'طلبات وظائف للتدقيق',
  'Purchases at the budget check': 'مشتريات عند تدقيق الميزانية', 'Purchases over budget to approve': 'مشتريات تتجاوز الميزانية بانتظار موافقتك',
  'Budget to approve': 'ميزانية بانتظار الموافقة', 'Vacancy requests to approve': 'طلبات وظائف بانتظار الموافقة', 'New complaints': 'شكاوى جديدة',
  // tasks today card
  'My tasks today': 'مهامي اليوم', 'Open →': 'فتح ←', 'Due today': 'مستحقة اليوم', 'Overdue': 'متأخرة', 'In review': 'قيد المراجعة', 'Done today': 'أُنجزت اليوم',
  'Nothing due today.': 'لا شيء مستحق اليوم.', 'Nothing due today. {n} coming up.': 'لا شيء مستحق اليوم. {n} قادمة.',
  'Could not load your tasks. Tap to try again.': 'تعذّر تحميل مهامك. اضغط للمحاولة مرة أخرى.',
  // department budget card
  'My department budget': 'ميزانية قسمي', 'Details →': 'التفاصيل ←', 'Budget': 'الميزانية', 'Spent': 'المصروف', 'Committed': 'الملتزم به',
  'In approval': 'قيد الموافقة', 'AED {n} available': '{n} درهم متاح', 'No budget this year': 'لا توجد ميزانية هذا العام',
  "Over by AED {n}. New purchases need the Chairman's approval.": 'تجاوز بمبلغ {n} درهم. المشتريات الجديدة تحتاج موافقة رئيس مجلس الإدارة.',
  'Accounts: journal entry, ledgers and reports': 'الحسابات: قيد يومية، دفاتر الأستاذ والتقارير',
  'The budget is not approved yet.': 'الميزانية لم تُعتمد بعد.',
  // tasks screen
  'Tasks': 'المهام', 'New task': 'مهمة جديدة', 'My Tasks': 'مهامي', 'Board': 'اللوحة', 'Calendar': 'التقويم', 'Repeating': 'متكررة', 'Timesheet': 'سجل الوقت',
  'Reports': 'التقارير', 'Stop': 'إيقاف', '{n} overdue · ': '{n} متأخرة · ', '{n} due today · {m} upcoming': '{n} مستحقة اليوم · {m} قادمة',
  'Team': 'الفريق', 'Team tasks': 'مهام الفريق', 'My list': 'قائمتي', 'Branch': 'الفرع', 'All tasks': 'كل المهام', 'Today': 'اليوم', 'Upcoming': 'القادمة', 'Assigned by me': 'أسندتها أنا', 'Following': 'أتابعها',
  'To Do': 'للتنفيذ', 'In Progress': 'قيد التنفيذ', 'In Review': 'قيد المراجعة', 'Done': 'منجزة', 'Cancelled': 'ملغاة',
  // purchase request form
  'New request': 'طلب جديد', '1. What do you need?': '1. ماذا تحتاج؟', '2. Pick a category': '2. اختر الفئة', '3. Choose the items': '3. اختر الأصناف',
  '4. Details': '4. التفاصيل', 'Total and approvals': 'الإجمالي والموافقات', 'Purchase': 'شراء', 'Issue from HO': 'صرف من المكتب الرئيسي', 'Bill approval': 'اعتماد فاتورة',
  'Goods or a service?': 'بضائع أم خدمة؟', 'Goods': 'بضائع', 'Service': 'خدمة', 'For store': 'للمتجر', 'Issue to store': 'صرف إلى المتجر',
  'How urgent?': 'ما مدى الاستعجال؟', 'Low': 'منخفض', 'Normal': 'عادي', 'High': 'مرتفع', 'Urgent': 'عاجل', 'Needed by': 'مطلوب بتاريخ',
  'Why is it needed?': 'لماذا هو مطلوب؟', 'Attachments': 'المرفقات', 'Photo': 'صورة', 'PDF / file': 'PDF / ملف', 'Save draft': 'حفظ كمسودة', 'Submit': 'إرسال',
  'Estimated total': 'الإجمالي التقديري', 'Total incl. VAT': 'الإجمالي شامل الضريبة', 'Add something not in the list': 'أضف صنفًا غير موجود في القائمة',
  'Why over budget?': 'لماذا يتجاوز الميزانية؟', '(the Chairman approves it)': '(يعتمده رئيس مجلس الإدارة)', '{d} budget': 'ميزانية {d}',
  'Budget {b} · used {u} · left {l}': 'الميزانية {b} · المستخدم {u} · المتبقي {l}', 'This request {a} → left after {l}': 'هذا الطلب {a} ← المتبقي بعده {l}',
  'Charged to your department. To charge another department, pick it under More options.': 'يُحمَّل على قسمك. لتحميله على قسم آخر اختره من «خيارات أخرى».',
  'After you send it:': 'بعد الإرسال:', '→ Chairman (over budget)': '← رئيس مجلس الإدارة (تجاوز الميزانية)',
  // Chairman report
  "Chairman's report": 'تقرير الرئيس', 'This week': 'هذا الأسبوع', 'This month': 'هذا الشهر', 'Listen': 'استماع', 'Copy text': 'نسخ النص', 'Copied': 'تم النسخ',
  'Open ›': 'فتح ›', 'Nothing urgent': 'لا شيء عاجل', '{n} section(s) need your attention': '{n} أقسام تحتاج انتباهك', 'Loading…': 'جارٍ التحميل…',
  "Built from the app's own data: procurement, department budgets, the imported books, HR and tasks. Complaints are never included.":
    'مُعد من بيانات التطبيق: المشتريات، ميزانيات الأقسام، الدفاتر المستوردة، الموارد البشرية والمهام. لا تُدرج الشكاوى أبدًا.',
};
