"""Small, validated local visualization preferences. No model or memory changes."""
PALETTES=("imperial","ocean","jade","ruby","silver")
DEFAULTS={"palette":"ocean","layout":"sectors","spacing":100,"node_size":100,"glow":55,"links":55,"motion":100,"labels":True,"stars":True,"rings":True,"highlight":True,"slots":True,"records":True}
def checked(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULTS):raise ValueError("Неполные настройки карты")
    out={}
    for k,default in DEFAULTS.items():
        v=value[k]
        if k=="palette":
            if v not in PALETTES:raise ValueError("Неизвестная палитра")
        elif k=="layout":
            if v not in ("sectors","classic","circles","hex","grid","network"):raise ValueError("Неизвестный вид карты")
        elif type(default) is bool:
            if type(v) is not bool:raise ValueError("Неверный переключатель")
        else:
            lo,hi={"spacing":(80,115),"node_size":(65,140),"glow":(0,100),"links":(0,100),"motion":(0,200)}[k]
            if type(v) is not int or not lo<=v<=hi:raise ValueError("Настройка вне допустимого диапазона")
        out[k]=v
    return out
