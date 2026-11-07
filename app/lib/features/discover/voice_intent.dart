/// Turns a spoken or typed request into a screen. Deterministic keyword match in Hindi, Marathi and English,
/// so it works without the AI and without the internet.
String? routeForRequest(String text) {
  final s = text.toLowerCase();
  bool has(List<String> words) => words.any(s.contains);

  if (has([
    'स्कॉलरशिप',
    'छात्रवृत्ति',
    'योजना',
    'पैसा',
    'पैसे',
    'हक',
    'scholar',
    'scheme',
    'yojana',
    'paisa',
    'paise',
    'haq',
    'शिष्यवृत्ती',
  ])) {
    return '/money';
  }
  if (has(['बटुआ', 'कमाई', 'बैलेंस', 'wallet', 'balance', 'earned', 'upi'])) return '/wallet';
  if (has(['मिशन', 'काम', 'mission', 'work', 'kaam', 'task', 'survey', 'सर्वे'])) return '/missions';
  if (has(['रास्ता', 'करियर', 'नौकरी', 'कोर्स', 'career', 'job', 'naukri', 'course', 'path', 'gps', 'बनना', 'banna'])) {
    return '/path';
  }
  if (has(['कार्ड', 'card', 'प्रमाणपत्र', 'certificate', 'credential'])) return '/card';
  if (has(['कहानी', 'मुझे जानो', 'मेरे बारे', 'kahani', 'about me', 'know me', 'story'])) return '/kahani';
  return null;
}
