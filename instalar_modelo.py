from pathlib import Path
import urllib.request,hashlib
target=Path('runtime/qwen.gguf')
target.parent.mkdir(exist_ok=True)
tmp=target.with_suffix('.part')
with urllib.request.urlopen('https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf',timeout=90) as response, tmp.open('wb') as out:
 while chunk:=response.read(1024*1024):
  out.write(chunk)
with tmp.open('rb') as f:
 if hashlib.file_digest(f,'sha256').hexdigest()!='74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db':
  raise ValueError('Falha ao verificar o modelo.')
tmp.replace(target)
print('OK')
