/// How the app asks for each eligibility fact (the `ask_fact` the rules engine picks).
/// Values must match the literals the scheme rules use (rules/SPEC.md: no type coercion).
library;

class FactOption {
  const FactOption(this.hi, this.en, this.value);

  final String hi;
  final String en;
  final Object value;
}

class FactQuestion {
  const FactQuestion({required this.hi, required this.en, required this.options, this.why, this.numeric = false});

  final String hi;
  final String en;
  final List<FactOption> options;

  /// Shown for sensitive facts (income, category): why Haq asks and that only the rules use it.
  final (String, String)? why;

  /// The student may also type an exact number.
  final bool numeric;
}

const _yesNo = [FactOption('हाँ', 'Yes', true), FactOption('नहीं', 'No', false)];

const factQuestions = <String, FactQuestion>{
  'class': FactQuestion(
    hi: 'तुम किस कक्षा में हो?',
    en: 'Which class are you in?',
    options: [
      FactOption('8', '8', 8),
      FactOption('9', '9', 9),
      FactOption('10', '10', 10),
      FactOption('11', '11', 11),
      FactOption('12', '12', 12),
    ],
  ),
  'school_type': FactQuestion(
    hi: 'तुम्हारा स्कूल कैसा है?',
    en: 'What kind of school is yours?',
    options: [
      FactOption('सरकारी', 'Government', 'government'),
      FactOption('अनुदानित', 'Aided', 'aided'),
      FactOption('ज़िला परिषद / नगर', 'Local body (ZP)', 'local_body'),
      FactOption('प्राइवेट', 'Private', 'private'),
    ],
  ),
  'family_income': FactQuestion(
    hi: 'घर की सालाना आमदनी कितनी है?',
    en: "What is your family's yearly income?",
    numeric: true,
    // Each bracket stores its upper bound, so "up to" rules (<=) are never wrongly passed.
    options: [
      FactOption('₹1 लाख से कम', 'Under ₹1 lakh', 100000),
      FactOption('₹1–2.5 लाख', '₹1–2.5 lakh', 250000),
      FactOption('₹2.5–3.5 लाख', '₹2.5–3.5 lakh', 350000),
      FactOption('ज़्यादा', 'More', 800000),
    ],
    why: ('सिर्फ़ योजना के नियम जाँचने के लिए। किसी को नहीं दिखता।', 'Only to check the scheme rules. Nobody else sees it.'),
  ),
  'nmms_exam_passed': FactQuestion(
    hi: 'क्या तुमने NMMS परीक्षा पास की है?',
    en: 'Have you passed the NMMS exam?',
    options: _yesNo,
  ),
  'gender': FactQuestion(
    hi: 'तुम लड़की हो या लड़का?',
    en: 'Are you a girl or a boy?',
    options: [FactOption('लड़की', 'Girl', 'female'), FactOption('लड़का', 'Boy', 'male'), FactOption('अन्य', 'Other', 'other')],
  ),
  'category': FactQuestion(
    hi: 'तुम्हारी श्रेणी क्या है?',
    en: 'What is your category?',
    options: [
      FactOption('SC', 'SC', 'sc'),
      FactOption('ST', 'ST', 'st'),
      FactOption('OBC', 'OBC', 'obc'),
      FactOption('सामान्य', 'General', 'general'),
    ],
    why: (
      'कुछ स्कॉलरशिप सिर्फ़ कुछ श्रेणियों के लिए हैं। यह सिर्फ़ Haq में पूछा जाता है।',
      'Some scholarships are only for some categories. Only Haq asks this.',
    ),
  ),
  'disability': FactQuestion(hi: 'क्या तुम्हें कोई दिव्यांगता है?', en: 'Do you have a disability?', options: _yesNo),
  'bpl_card': FactQuestion(
    hi: 'क्या घर में BPL / राशन कार्ड है?',
    en: 'Does your family have a BPL ration card?',
    options: _yesNo,
  ),
};

/// For a fact we have no question for: yes/no, plus free text.
FactQuestion questionFor(String fact) =>
    factQuestions[fact] ??
    FactQuestion(hi: '${fact.replaceAll('_', ' ')}?', en: '${fact.replaceAll('_', ' ')}?', options: _yesNo, numeric: true);

/// Typed answers: numbers stay numbers, yes/no become booleans.
Object parseTyped(String text) {
  final t = text.trim().toLowerCase().replaceAll(',', '').replaceAll('₹', '');
  final n = int.tryParse(t);
  if (n != null) return n;
  if (['yes', 'haan', 'हाँ', 'true'].contains(t)) return true;
  if (['no', 'nahi', 'नहीं', 'false'].contains(t)) return false;
  return text.trim();
}
