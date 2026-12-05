"""Kosmos : écriture sûre dans un projet cible. Stdlib uniquement ; partagé par pq_check, foundations,
security_kit, design_audit et scaffold_memory.

Aucune écriture ne passe par un lien symbolique ou une jonction Windows (le fichier ou un dossier parent jusqu'à
la racine du projet) ni ne sort du projet. Les dossiers manquants sont créés un par un, chacun vérifié. Un refus
lève `UnsafeWrite` (une `OSError`) avant d'écrire quoi que ce soit.
"""
import os
import shutil
import time
from pathlib import Path

REFUSED = "destination refusée (lien, jonction ou hors de la cible)"


class UnsafeWrite(OSError):
    """Destination refusée : lien symbolique, jonction, ou chemin qui sort de la cible."""


def is_junction(p):
    fn = getattr(os.path, "isjunction", None)
    if fn:
        return fn(p)
    try:                                           # Python < 3.12 : point de réanalyse sans être un lien
        st = os.lstat(p)
        return bool(getattr(st, "st_file_attributes", 0) & 0x400) and not os.path.islink(p)
    except OSError:
        return False


def is_link(p):
    """Lien symbolique (même cassé) ou jonction."""
    return Path(p).is_symlink() or is_junction(p)


def outside(root, p):
    """Vrai si `p` est un lien, passe par un lien ou une jonction, ou sort de la cible : jamais lu pour écrire."""
    if p.is_symlink() or is_junction(p):
        return True
    cur = p.parent
    while cur != root and root in cur.parents:
        if cur.is_symlink() or is_junction(cur):
            return True
        cur = cur.parent
    try:
        return not p.resolve().is_relative_to(root.resolve())
    except OSError:
        return True


def unsafe_dest(root, dest):
    """Vrai si écrire `dest` passerait par un lien ou une jonction (le fichier ou un dossier parent jusqu'à la
    racine), ou sortirait de la cible. `is_symlink()` repère aussi un lien cassé (pour lui, exists() est faux)."""
    root = Path(root).resolve()
    dest = Path(dest)
    if not dest.is_absolute():
        dest = root / dest
    return dest.is_symlink() or outside(root, dest)


def inside(root, dest):
    """Vrai si `dest` est sous `root` (chemins absolus, sans suivre de lien ; ou une fois la racine résolue)."""
    dest = Path(os.path.abspath(dest))
    root = Path(os.path.abspath(root))
    return dest.is_relative_to(root) or dest.is_relative_to(root.resolve())


def refused(dest):
    return UnsafeWrite(f"{REFUSED} : {dest}")


def safe_mkdir(root, d):
    """Crée `d` (et ses parents) sous `root`, un dossier à la fois : refus si l'un d'eux est un lien ou une jonction,
    déjà là ou apparu entre-temps. Jamais de création à travers un lien."""
    d = Path(os.path.abspath(d))
    for base in (Path(os.path.abspath(root)), Path(root).resolve()):
        if d.is_relative_to(base):
            break
    else:
        raise refused(d)
    cur = base
    for part in d.relative_to(base).parts:
        cur = cur / part
        if is_link(cur):
            raise refused(cur)
        try:
            cur.mkdir()
        except FileExistsError:
            pass
        if is_link(cur):                            # remplacé entre-temps
            raise refused(cur)
        if not cur.is_dir():
            raise NotADirectoryError(f"pas un dossier : {cur}")
    return d


def _check_dirs(root, dest):
    if unsafe_dest(root, dest):
        raise refused(dest)
    safe_mkdir(root, dest.parent)
    if unsafe_dest(root, dest):                     # un dossier a pu être remplacé entre-temps
        raise refused(dest)


_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_BINARY = getattr(os, "O_BINARY", 0)


def safe_backup(root, src, dest):
    """Copie `src` vers `dest` sans jamais suivre de lien : création exclusive (O_EXCL, O_NOFOLLOW si dispo).
    Lève UnsafeWrite (lien, jonction, hors cible) ou FileExistsError (destination déjà là)."""
    dest = Path(dest)
    _check_dirs(root, dest)
    data = Path(src).read_bytes()
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _BINARY, 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        shutil.copystat(src, dest, follow_symlinks=False)
    except OSError:
        pass


def safe_write_bytes(root, dest, data):
    """Écrit `data` dans `dest` (dans la cible) sans suivre de lien : fichier temporaire créé exclusivement dans le
    même dossier, puis remplacement atomique (un remplacement ne suit pas un lien, il remplace l'entrée)."""
    dest = Path(dest)
    _check_dirs(root, dest)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.{int(time.time() * 1000)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _BINARY, 0o644)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if unsafe_dest(root, dest):
            raise refused(dest)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def safe_write_text(root, dest, text):
    """Comme safe_write_bytes, en UTF-8, fins de ligne gardées telles quelles."""
    safe_write_bytes(root, dest, text.encode("utf-8"))


def write_in(root, dest, data):
    """Écrit `data` (texte ou octets). Dans la cible : toujours par l'écriture sûre. Hors de la cible (--out
    explicite, dossier temporaire) : écriture normale."""
    data = data.encode("utf-8") if isinstance(data, str) else data
    if root is not None and inside(root, dest):
        safe_write_bytes(root, Path(os.path.abspath(dest)), data)
        return
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def first_unsafe(root, rels):
    """Premier chemin (relatif à `root`) dont l'écriture passerait par un lien ou une jonction, sinon None."""
    root = Path(root)
    for rel in rels:
        if unsafe_dest(root, root / rel):
            return Path(rel).as_posix()
    return None

