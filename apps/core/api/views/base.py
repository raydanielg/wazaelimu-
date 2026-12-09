from rest_framework import status, viewsets

from apps.common.responses.standard import success_response


class BaseCoreViewSet(viewsets.ModelViewSet):
    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data, request=request)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return success_response(
            serializer.data,
            message="Resource created successfully.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return success_response(
            serializer.data, message="Resource updated successfully.", request=request
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return success_response(
            None,
            message="Resource deleted successfully.",
            status_code=status.HTTP_204_NO_CONTENT,
            request=request,
        )
