(() => {
  const $ = (selector, root=document) => root.querySelector(selector);
  const dialog = $("#profileDialog"), form = $("#profileForm"), nameInput = $("#profileNameInput");
  if (!dialog || !form || !nameInput) return;
  const photoInput = $("#profilePhotoInput"), preview = $("#profilePhotoPreview"), message = $("#profileMessage");
  const saveButton = $("#saveProfileButton"), removeButton = $("#removeProfilePhoto");
  const avatars = [...document.querySelectorAll(".profile-avatar,.top-avatar")];
  const fallbackName = "Duarte";
  const initials = value => {
    const words = String(value || fallbackName).trim().split(/\s+/).filter(Boolean);
    return (words.length > 1 ? words[0][0] + words.at(-1)[0] : (words[0] || "DU").slice(0, 2)).toLocaleUpperCase("pt-BR");
  };
  const setAvatar = (element, name, photo) => {
    element.textContent = photo ? "" : initials(name);
    element.style.backgroundImage = photo ? `url("${photo}")` : "";
    element.classList.toggle("has-profile-photo", Boolean(photo));
    if (element.matches("button")) element.setAttribute("aria-label", `Editar perfil de ${name}`);
  };
  let saved = {displayName:fallbackName, photo:null}, draftPhoto = null, originalFocus = null, busy = false;
  const setMessage = (text, state="") => { message.textContent = text; message.dataset.state = state; };
  const setPreview = (photo, name) => {
    preview.textContent = photo ? "" : initials(name);
    preview.style.backgroundImage = photo ? `url("${photo}")` : "";
    preview.classList.toggle("has-profile-photo", Boolean(photo));
    removeButton.hidden = !photo;
  };
  const setBusy = value => { busy = value; saveButton.disabled = value; $("#chooseProfilePhoto").disabled = value; removeButton.disabled = value; saveButton.textContent = value ? "Salvando…" : "Salvar alterações"; };
  const applyProfile = profile => {
    saved = {displayName:String(profile.displayName || fallbackName), photo:profile.photo || null};
    const name = saved.displayName || fallbackName;
    avatars.forEach(element => setAvatar(element, name, saved.photo));
    const label = $("#profileDisplayName"); if (label) label.textContent = name;
    setPreview(saved.photo, name);
  };
  const request = async (url, options={}) => {
    const response = await fetch(url, {credentials:"same-origin", cache:"no-store", headers:{Accept:"application/json", ...(options.body ? {"Content-Type":"application/json"} : {})}, ...options});
    let result={}; try { result=await response.json(); } catch {}
    if (!response.ok) throw new Error(result.error || (response.status===401 ? "Sessão encerrada. Entre novamente." : "Não foi possível salvar o perfil."));
    return result;
  };
  const open = async trigger => {
    if (busy || !dialog.hidden) return;
    originalFocus = trigger || document.activeElement;
    dialog.hidden = false; document.body.classList.add("profile-dialog-open");
    form.reset(); draftPhoto = null; setMessage("Carregando seu perfil…"); setBusy(true);
    try {
      applyProfile(await request("/api/profile")); nameInput.value=saved.displayName; draftPhoto=saved.photo;
      setPreview(draftPhoto,saved.displayName); setMessage("");
    } catch(error) { setMessage(error.message,"error"); }
    finally { setBusy(false); nameInput.focus(); }
  };
  const close = () => {
    if (busy) return;
    dialog.hidden = true; document.body.classList.remove("profile-dialog-open"); photoInput.value="";
    if (originalFocus?.isConnected) originalFocus.focus();
  };
  document.addEventListener("click", event => {
    const trigger=event.target.closest(".profile-open"); if(trigger){open(trigger);return;}
    if(event.target.closest("[data-profile-close]")){close();return;}
    if(event.target===dialog)close();
    if(event.target.closest("#chooseProfilePhoto"))photoInput.click();
    if(event.target.closest("#removeProfilePhoto")){draftPhoto=null;photoInput.value="";setPreview(null,nameInput.value);setMessage("A foto será removida ao salvar.");}
  });
  nameInput.addEventListener("input",()=>setPreview(draftPhoto,nameInput.value));
  photoInput.addEventListener("change", async () => {
    const file=photoInput.files?.[0]; if(!file)return;
    if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>2*1024*1024){setMessage("Escolha uma imagem PNG, JPEG ou WebP de até 2 MB.","error");photoInput.value="";return;}
    try {
      const url=URL.createObjectURL(file), image=new Image();
      await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(new Error("O arquivo selecionado não é uma imagem íntegra."));image.src=url;});
      if(image.width*image.height>12_000_000)throw new Error("A imagem excede as dimensões permitidas.");
      const reader=new FileReader(); const encoded=await new Promise((resolve,reject)=>{reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error("Não foi possível ler a imagem."));reader.readAsDataURL(file);});
      draftPhoto=encoded;setPreview(draftPhoto,nameInput.value);setMessage("Prévia pronta. Salve para aplicar a foto.");
      URL.revokeObjectURL(url);
    } catch(error) { setMessage(error.message,"error");photoInput.value=""; }
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();if(busy)return;
    const displayName=nameInput.value.trim();
    if(!displayName){setMessage("Informe o nome que será exibido no painel.","error");nameInput.focus();return;}
    if(displayName.length>80){setMessage("O nome exibido pode ter até 80 caracteres.","error");return;}
    setBusy(true);setMessage("Salvando seu perfil…");
    try { applyProfile(await request("/api/profile",{method:"POST",body:JSON.stringify({displayName,photo:draftPhoto,removePhoto:!draftPhoto})}));setMessage("Perfil salvo com sucesso.","success");setTimeout(close,350); }
    catch(error){setMessage(error.message,"error");}
    finally{setBusy(false);}
  });
  document.addEventListener("keydown",event=>{
    if(dialog.hidden)return;
    if(event.key==="Escape"){event.preventDefault();close();return;}
    if(event.key==="Tab"){
      const controls=[...dialog.querySelectorAll('button:not([disabled]):not([hidden]),input:not([disabled]):not([hidden])')].filter(x=>x.offsetParent!==null);
      if(!controls.length)return;
      const first=controls[0],last=controls.at(-1);
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
    }
  });
  avatars.forEach(element=>setAvatar(element,fallbackName,null));
  request("/api/profile").then(applyProfile).catch(()=>{});
})();
