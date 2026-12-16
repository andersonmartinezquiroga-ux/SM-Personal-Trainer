# WORK — acceso restringido real (16-dic-2026)

Tras autorización directa de Samuel, se creó exclusivamente en la rama aislada de Neon un rol `ia360_receipt_read`. No se usó el propietario como credencial de aplicación ni se cambiaron accesos existentes. La contraseña no se registra en este archivo ni en GitHub.

## Provisionamiento y comprobación de privilegios

```sql
CREATE ROLE ia360_receipt_read NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 1;
GRANT CONNECT ON DATABASE ia360_render_pilot TO ia360_receipt_read;
GRANT USAGE ON SCHEMA public TO ia360_receipt_read;
GRANT SELECT ON TABLE public.render_kairos_diagnostic TO ia360_receipt_read;
ALTER ROLE ia360_receipt_read SET default_transaction_read_only = on;
-- Habilitar LOGIN con secreto aleatorio exclusivamente por canal privado.
```

La consulta de privilegios en Neon devolvió SELECT=true; INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER=false; CREATE en public=false; superusuario, createrole, createdb, herencia, replicación y bypass RLS=false. En la otra base de la misma rama, la prueba de privilegios de esquema y tabla ajenos devolvió false y CREATE=false. No se hizo ninguna escritura de prueba en esos objetos. No se revocaron privilegios PUBLIC de conexión a otras bases: la separación comprobada corresponde al contenido y privilegios de objetos.

Tras habilitar LOGIN se ejecutó la siguiente consulta por Neon SQL API especificando explícitamente `role_name=ia360_receipt_read`, no por propietario ni SET ROLE:

```sql
SELECT current_user, current_setting('transaction_read_only') AS read_only,
       identity, receipt, state
FROM public.render_kairos_diagnostic WHERE slot=1;
```

Resultado real:
```
current_user=ia360_receipt_read
read_only=on
identity=kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185
receipt=8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e
state=complete
```

Neon plan free; no cambio de plan, producción, Render piloto activo ni otro agente. Aún no se ha comprobado la lectura desde un servidor/preview IA 360. Para ello debe inyectarse el secreto de este rol únicamente en un entorno servidor aislado, nunca en cliente, logs ni repositorio. Si se usa Render, preservar las pruebas activas existentes. Se requiere seleccionar/confirmar el workspace antes de cualquier despliegue y mantener plan free.
