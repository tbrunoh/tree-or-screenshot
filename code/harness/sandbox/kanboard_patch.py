"""Kanboard draws modal Save buttons with script inside its pop-up only, so a form opened by its address cannot be
submitted. Render the button as plain HTML so every form carries it (it still works inside the pop-up)."""
import re
p = "/opt/sandbox/kanboard/app/Helper/ModalHelper.php"
s = open(p).read()
m = re.search(r"public function submitButtons\(array \$params = array\(\)\)\s*\{", s)
assert m, "submitButtons not found"
inject = ("\n        $label = isset($params['submitLabel']) ? $params['submitLabel'] : t('Save');\n"
          "        return '<div class=\"form-actions\"><button type=\"submit\" class=\"btn btn-blue\">'"
          ".htmlspecialchars($label, ENT_QUOTES, 'UTF-8').'</button></div>';\n")
s = s[:m.end()] + inject + s[m.end():]
open(p, "w").write(s)
print("kanboard patched: submitButtons renders a plain Save button")
